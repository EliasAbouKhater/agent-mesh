"""Takes the handbook pages the app searches from Clef's public handbook, at one fixed commit.

The handbook is released under CC0. Contracts, the offer letter and the equity papers are left out,
and email addresses and links to private files are removed. Needs git and the network; run it again
only to rebuild `handbook/`.

Usage: python scripts/fetch_handbook.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = "https://github.com/clef/handbook"
COMMIT = "a9a576eb7362d76a5435de69b83bdb650bd86e90"
TARGET = Path(__file__).resolve().parent.parent / "handbook"
PAGES = {
    "Benefits and Perks": [
        "Continuing Education", "Healthcare and Disability Insurance", "Holiday List", "New Parent Leave",
        "Other Protected Absences", "Referral Bonuses", "Sabbatical", "Vacation and Sick Leave",
    ],
    "Employment Policies": [
        "At-Will Employment", "Code of Conduct in the Community", "Complaint Policy", "Drug and Alcohol Policy",
        "Employee Privacy", "Equal Opportunity Employment", "Working Remotely",
    ],
    "Onboarding Documents": [
        "Communication and Transparency", "Direct Reports", "Objectives and Key Results", "One on Ones",
        "Welcome to Clef",
    ],
    "Operations Documents": [
        "Budgeting", "Effective Meetings", "Hack Weeks", "Interview Process", "Onboarding", "Sharing Files",
    ],
}
CREDITS = f"""# Credits

The pages in `pages/` come from the Clef Employee Handbook: {SOURCE}, at commit
`{COMMIT}`. Its authors released it under CC0 1.0 Universal (see `LICENSE` here).

Changed from the original: email addresses and links to private files are removed. Contracts, the offer
letter and the equity papers are not included. The policies are sample data: they are not this team's
rules and not advice.
"""

PRIVATE_LINK = r"(?:mailto:|https?://(?:docs|drive)\.google\.com/)"
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def clean(text: str) -> str:
    """The page without email addresses and links to private files; a link's words stay."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(rf"\[([^\]]*)\]\({PRIVATE_LINK}[^)]*\)", r"\1", text)
    text = re.sub(rf"{PRIVATE_LINK}[^\s)<\"]*", "[link removed]", text)
    return EMAIL.sub("[email removed]", text).rstrip() + "\n"


def git(clone: Path, *arguments: str) -> str:
    """One git command in the clone; its text, whatever bytes it holds."""
    done = subprocess.run(["git", "-C", str(clone), *arguments], capture_output=True, check=True)
    return done.stdout.decode("utf-8", errors="replace")


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        clone = Path(folder)
        subprocess.run(["git", "clone", "--quiet", "--no-checkout", SOURCE, str(clone)], check=True)
        licence = git(clone, "show", f"{COMMIT}:LICENSE")
        if not licence.startswith("CC0 1.0 Universal"):
            print("The licence at that commit is not CC0: nothing taken.", file=sys.stderr)
            return 1
        shutil.rmtree(TARGET / "pages", ignore_errors=True)
        (TARGET / "pages").mkdir(parents=True)
        for section, names in PAGES.items():
            for name in names:
                page = clean(git(clone, "show", f"{COMMIT}:{section}/{name}.md"))
                (TARGET / "pages" / f"{name}.md").write_text(page, encoding="utf-8")
    (TARGET / "LICENSE").write_text(licence, encoding="utf-8")
    (TARGET / "CREDITS.md").write_text(CREDITS, encoding="utf-8")
    print(f"{sum(map(len, PAGES.values()))} pages written to {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
