"""Decision Benchmark — a small but real evaluation harness for the Decision
Engine.

Engine-agnostic by design: scenarios + expected results are ground truth, the
ReasoningEngine is injected. Today it measures the scripted engine; the same
dataset will measure a real LLM engine later (Phase 5) with no changes here.
"""
