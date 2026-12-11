"""Record a human decision about a saved, reviewed proposal."""

import argparse
import hashlib
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from multi_agent_developer.testing import RunStatus
from multi_agent_developer.workflow import FeatureProposal


class DecisionRecord(BaseModel):
    decision: Literal["approve", "request-revision"]
    reason: str
    report_sha256: str
    report: FeatureProposal


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Saved UTF-8 JSON from --review")
    parser.add_argument("decision", choices=["approve", "request-revision"])
    parser.add_argument("--reason", default="", help="Explain the decision")
    args = parser.parse_args(argv)
    try:
        raw = args.report.read_bytes()
        report = FeatureProposal.model_validate_json(raw.decode("utf-8-sig"))
    except (OSError, ValidationError, UnicodeError):
        parser.error("Supply a readable UTF-8 JSON proposal from --review.")

    if report.review is None or report.test_result is None:
        parser.error("The report must include a test result and a review.")
    reason = args.reason.strip()
    if args.decision == "approve":
        if report.test_result.status != RunStatus.PASSED:
            parser.error("Approval requires a passing test result.")
        if report.review.recommendation == "request_changes" and not reason:
            parser.error("Give --reason to approve despite the review findings.")
    elif not reason:
        parser.error("Give --reason to request a revision.")

    record = DecisionRecord(
        decision=args.decision,
        reason=reason,
        report_sha256=hashlib.sha256(raw).hexdigest(),
        report=report,
    )
    print(record.model_dump_json(indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
