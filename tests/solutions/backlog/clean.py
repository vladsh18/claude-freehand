def dedupe(rows):
    out = {}
    for r in rows:
        out[r["email"]] = r
    return list(out.values())
