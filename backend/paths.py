"""Where runtime data lives.

Data files stay in the project root (next to app.py), not next to the code that
reads them: local_users.json, job_store/, public_base_url.txt,
thermoworks_sidecar_url.txt. All are gitignored.
"""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
