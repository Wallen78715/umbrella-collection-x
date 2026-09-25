"""Mutation-harness selection guard, kept outside scripts/mutation.py so that the harness's own table (which quotes
anchors) never duplicates the line a mutant targets."""


def unknown_selection(requested, known):
    """Requested mutant ids that do not exist. A run that names any of them is invalid and must do nothing."""
    return sorted(set(requested) - set(known))
