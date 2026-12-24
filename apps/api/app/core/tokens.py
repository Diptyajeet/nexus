import math


def estimate_tokens(text: str) -> int:
    """A cheap estimate that errs high: about 4 characters or 0.75 words per token.

    It avoids shipping a tokenizer for each model. Budgets leave room for the error.
    """
    return max(math.ceil(len(text) / 4), math.ceil(len(text.split()) * 1.33))
