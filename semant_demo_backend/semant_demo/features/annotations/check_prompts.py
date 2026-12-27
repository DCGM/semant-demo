"""Prompt constants of the annotation quality check (#980), importable without the application
(the fake LLM provider recognizes a check's batch by ``CHECK_REQUEST``)."""

CHECK_REQUEST = "Review the annotations above and answer with the JSON object only."
"""Ends the user message of every batch."""
