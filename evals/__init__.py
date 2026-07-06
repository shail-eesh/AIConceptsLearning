"""Evaluation harness for PortfolioPilot (ADR-006: eval-gated CI).

New behavior ⇒ new evals. A golden set of Q&A is run through the real chat pipeline; the
harness checks the model routed to the right tool and grounded its answer in real numbers.
The runner logic is unit-tested with a scripted fake; live measurement needs a model key.
"""
