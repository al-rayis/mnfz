
import os

# The suite reuses a few synthetic accounts for many books; the cap has its own test.
os.environ.setdefault("MNFZ_MAX_USER_CLOUD_PDFS", "1000")
