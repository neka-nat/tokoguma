"""Self-contained RS02 chassis. CAD review, never a command or a power-on sequence."""


def invalidate_audit(out):
    """A failed build or repeated audit must not reuse an earlier success."""
    (out / "audit.json").write_text('{"status":"INCOMPLETE","hardware":"UNTESTED"}\n')
