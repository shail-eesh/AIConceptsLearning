"""Tool registry & the F2 portfolio tools.

Tools are the bridge between the LLM (which decides *what* to do) and the deterministic
domain (which actually does it). Every tool declares a permission scope; the chat runtime
is handed an allowlist and literally cannot invoke anything outside it (ADR-004).
"""
