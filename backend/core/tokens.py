MESSAGE_OVERHEAD = 8


def estimate_tokens(text: str) -> int:
    """Err on the high side, because each model has its own tokenizer.

    English averages four to five bytes a token. Scripts that need three bytes a character
    come out near one token a character.
    """
    return len(text.encode()) // 3 + 1
