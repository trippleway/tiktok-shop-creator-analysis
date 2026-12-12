"""The playbook's numbers must match the published summary tables (Phase 4 acceptance)."""

from src import check_report


def test_every_report_number_matches_summary_tables():
    assert check_report.check(check_report.REPORT.read_text()) == []


def test_checker_catches_a_changed_number():
    text = check_report.REPORT.read_text().replace("**$115** for Mid", "**$151** for Mid")
    assert check_report.check(text)


def test_readme_numbers_match_tables():
    assert check_report.check(check_report.README.read_text(), check_report.README_CLAIMS) == []
