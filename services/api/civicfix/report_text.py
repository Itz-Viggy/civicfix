"""Deterministic composition; observations never enter model inference."""


def compose_report(description, observations='', location=None):
    description, observations = description.strip(), observations.strip()
    attributed = f'The reporter states: "{observations}"' if observations else ''
    body = '\n\n'.join(part for part in (description, attributed) if part)
    label = location.get('label', '').strip() if location and location.get('confirmed') is True else ''
    return f'At {label}: {body}' if label and body else body
