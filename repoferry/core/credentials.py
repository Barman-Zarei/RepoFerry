"""Secure token storage: OS keyring when available, otherwise memory-only (never plaintext on disk)."""
try:
    import keyring
except Exception:  # pragma: no cover
    keyring = None

SERVICE = "RepoFerry"
_memory = {}


def save_token(role, token):
    if keyring:
        try:
            keyring.set_password(SERVICE, role, token)
            return "keyring"
        except Exception:
            pass
    _memory[role] = token
    return "session"


def load_token(role):
    if keyring:
        try:
            t = keyring.get_password(SERVICE, role)
            if t:
                return t
        except Exception:
            pass
    return _memory.get(role)


def delete_token(role):
    _memory.pop(role, None)
    if keyring:
        try:
            keyring.delete_password(SERVICE, role)
        except Exception:
            pass
