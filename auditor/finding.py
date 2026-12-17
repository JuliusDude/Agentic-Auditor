from dataclasses import dataclass, field


@dataclass(frozen=True, order=True)
class Step:
    kind: str
    file: str
    line: int
    label: str


@dataclass(frozen=True)
class Finding:
    rule_id: str
    file: str
    line: int
    evidence: str
    explanation: str
    guidance: str
    severity: str = "high"
    confidence: str = "high"
    trace: tuple[Step, ...] = ()
    suggested_fix: str | None = None
    verified: bool | None = None

    def sort_key(self):
        rank = ("critical", "high", "medium", "low").index(self.severity)
        return rank, self.file, self.line, self.rule_id, self.trace


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    scanned: int = 0
    excluded: int = 0

    @property
    def exit_code(self) -> int:
        return 2 if self.diagnostics else int(bool(self.findings))
