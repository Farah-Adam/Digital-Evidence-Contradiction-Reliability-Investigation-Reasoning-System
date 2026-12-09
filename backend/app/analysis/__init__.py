"""Deterministic, explainable reasoning rules (Phase B).

Rules are pure functions over ``EventView`` objects and investigator-declared dependency
links. They produce ``Candidate`` findings, never conclusions. ``engine.py`` persists them.
"""
