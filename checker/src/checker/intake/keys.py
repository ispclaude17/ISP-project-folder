"""How the backend presents a Supabase key. Old keys are JWTs and go in both headers; new-style keys (sb_secret_..., sb_publishable_...)
are not JWTs, and Supabase refuses them as a bearer token, so they go in the apikey header only."""


def key_headers(key: str) -> dict[str, str]:
    headers = {"apikey": key}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers
