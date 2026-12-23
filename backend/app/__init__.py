import os

# The SDK reads this once, on import, and defaults to the US storage domain.
os.environ.setdefault("X_ZOHO_STRATUS_RESOURCE_SUFFIX", ".zohostratus.in")
