"""Copy shared files into each function, because every function is deployed as a separate folder."""
import shutil
from pathlib import Path

ROOT = Path(__file__).parent
COPIES = [
    *((ROOT / "_shared" / "common.py", ROOT / name / "common.py") for name in ("notifications", "reminders", "certificates")),
    (ROOT.parent / "backend" / "app" / "auth" / "college_email.py", ROOT / "signup_validation" / "college_email.py"),
]

if __name__ == "__main__":
    for source, target in COPIES:
        shutil.copyfile(source, target)
        print(f"{source.name} -> {target.parent.name}/")
