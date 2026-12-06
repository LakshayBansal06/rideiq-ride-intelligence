"""Git clean filter for the semantic model's DataFolder parameter.

The local copy keeps the real path (Power BI needs it to refresh). What gets committed is a placeholder, so no
machine-specific folder path ends up in the repository. After cloning, run scripts/02_build_model.py (or edit the
DataFolder parameter in Power BI Desktop) to point the model at your own Data folder.

Configured by:  git config filter.datafolder.clean "python -P scripts/git_clean_datafolder.py"
                git config filter.datafolder.smudge cat
"""
import re
import sys

PLACEHOLDER = r"C:\path\to\rideiq\Data" + "\\"
text = sys.stdin.buffer.read().decode("utf-8")
text = re.sub(r'^(expression DataFolder = ")[^"]*(")', lambda m: m.group(1) + PLACEHOLDER + m.group(2), text, flags=re.M)
sys.stdout.buffer.write(text.encode("utf-8"))
