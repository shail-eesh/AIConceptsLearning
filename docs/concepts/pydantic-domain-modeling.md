# Concept: Pydantic v2 domain modeling (immutable value objects, Decimal money)

## What it is
Modeling the business domain as small, **validated, immutable value objects** using
Pydantic v2. Each model carries its own validation rules, so an invalid object simply
cannot be constructed. Three ideas combine here:

- **Value objects** — a `Ticker` or a `Holding` is defined by its *values*, not an
  identity. Two Holdings with identical fields are equal.
- **Immutability** (`frozen=True`) — once built, a value never changes; you create a
  new one instead. Removes "who mutated this?" bugs; makes objects hashable/cacheable.
- **Decimal for money** — exact base-10 arithmetic instead of lossy binary `float`.

## Where implemented
- `src/portfoliopilot/domain/models.py` — `Holding`, `Quote`, `Watchlist`,
  `PositionPnL`, `PortfolioPnL`, and the annotated `Ticker`/`Money`/`Price`/`Quantity`
  types.
- `tests/domain/test_models.py` — pins every rule (dedup order, immutability, alphabet,
  positivity, `extra="forbid"`).
- Grep marker: `# CONCEPT: pydantic-domain-modeling`.

## How it works here
Reusable field types are `Annotated` aliases: `Price = Annotated[Decimal, Field(gt=0)]`,
and `Ticker` combines a `BeforeValidator` (strip + uppercase) with `StringConstraints`
(length + alphabet). A shared `_Frozen` base sets `frozen=True, extra="forbid()"` so
every model is immutable and rejects unknown fields. Derived numbers (e.g.
`Holding.cost_basis`) are `@property` computations — deterministic code, never stored,
so they can't drift from their inputs. `Watchlist.create()` is a factory that
de-duplicates tickers while preserving first-seen order.

**The `BeforeValidator` gotcha (real bug we hit):** Pydantic checks a field's `pattern`
against the *raw* input, before `StringConstraints`' own `strip_whitespace`/`to_upper`
flags transform it. So `" reliance "` failed an uppercase-only pattern. Fix: normalize
in a `BeforeValidator` (runs first), then let the pattern validate the clean value.

## Why this design
ADR-006 (maintainability) + hard rule #1 (LLM never computes numbers; deterministic
code does). Validating at construction pushes error detection to the *boundary* — a bad
API payload or drifted DB row fails loudly where it enters, not three layers deep.
Decimal makes the "deterministic code that does the math" trustworthy to the paise.

## Pros / Cons
- **Pros:** invalid states unrepresentable; validation logic lives with the data (DRY);
  immutability + hashing are free; Decimal removes float rounding; great error messages.
- **Cons:** Pydantic validation has a small runtime cost (negligible here, matters in
  tight loops); Decimal is more verbose than float and needs care mixing with floats;
  `frozen=True` means "updates" allocate a new object (fine — these are values).

## Alternatives
- **Plain `@dataclass`:** lighter, no dependency, but no validation and weaker
  JSON/schema integration. *When:* internal structs that never cross a boundary.
- **`attrs`:** excellent, validators available, but Pydantic's FastAPI/JSON-Schema
  integration is the reason it wins for a web API. *When:* non-web libraries.
- **`float` for money:** faster and simpler — and wrong for finance. Rejected outright.
- **Mutable ORM entities as the domain model** (anemic/active-record): couples the
  domain to the DB and invites mutation bugs; we keep ORM rows in the adapter layer and
  map to these pure models instead (see Step 2).

## Interview Q&A
- **Q:** Why Decimal and not float for prices? **A:** Binary float can't represent
  0.1 exactly; errors compound across shares and holdings. Decimal is exact base-10 —
  essential when the whole system's promise is "the numbers are always right."
- **Q:** Why immutable models? **A:** They're value objects; immutability removes
  aliasing/mutation bugs, makes them hashable and safe to cache and pass across async
  boundaries. To "change" one you construct a new one — cheap and explicit.
- **Q:** Where does validation happen? **A:** At construction, at the system boundary.
  `extra="forbid"` + typed constrained fields mean malformed input fails immediately
  with a precise error, instead of propagating a bad value deeper.
- **Q:** Isn't putting `cost_basis` in the model mixing data and logic? **A:** It's a
  pure derived value (`qty x price`), computed on demand — not stored state and not a
  side-effect. Deriving it keeps it always consistent; that's exactly the deterministic
  arithmetic we *want* in code rather than in an LLM.
