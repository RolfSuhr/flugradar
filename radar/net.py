"""Kleine HTTP-Helfer (Browser-Signatur via curl_cffi)."""
from curl_cffi import requests as _rq

_S = None


def session():
    global _S
    if _S is None:
        _S = _rq.Session(impersonate="chrome")
    return _S


def get_json(url, params=None, timeout=30, headers=None):
    r = session().get(url, params=params, timeout=timeout, headers=headers or {})
    r.raise_for_status()
    return r.json()
