from ..finding import Finding


def detect(file: str, source: str) -> list[Finding]:
    # Pinned detect-secrets 1.5.0. Its line processor lets us reuse the bounded
    # input without reopening a path or reading a target-supplied baseline.
    from detect_secrets.core.scan import _process_line_based_plugins
    from detect_secrets.settings import default_settings

    with default_settings() as settings:
        settings.disable_filters("detect_secrets.filters.common.is_ignored_due_to_verification_policies")
        matches = _process_line_based_plugins(
            lines=list(enumerate(source.splitlines(), 1)), filename=file,
        )
        lines = sorted({match.line_number for match in matches})
    return [
        Finding("AGT007", file, number, "Possible credential [REDACTED]",
                "A credential pattern appears in a local file.",
                "Remove embedded credentials and rotate any exposed values.",
                confidence="medium")
        for number in lines
    ]
