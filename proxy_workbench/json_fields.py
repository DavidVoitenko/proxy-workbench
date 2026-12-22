"""Strict object-pairs hooks used by JSON readers."""


def unique_fields(pairs):
    """JSON readers exposing the duplicate_field error use this hook."""
    return unique_pairs(pairs, 'duplicate_field')


def unique_pairs(pairs, *error_args):
    """Reject the first duplicate without consuming the rest of the input."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(*error_args)
        result[key] = value
    return result


def unique_sized_pairs(pairs, *error_args):
    """Preserve readers that consume all pairs before checking the size."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError(*error_args)
    return result
