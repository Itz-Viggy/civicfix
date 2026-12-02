"""Shared output limits for local inference and the API; no model imports."""
import re

MAX_DESCRIPTION_WORDS = 120
MAX_DESCRIPTION_SENTENCES = 5


def description_within_limits(text):
    # Targets are prompt guidance, not minimums: sparse evidence may be brief.
    return (len(text.split()) <= MAX_DESCRIPTION_WORDS
            and len(re.findall(r'[.!?](?:\s|$)', text)) <= MAX_DESCRIPTION_SENTENCES)
