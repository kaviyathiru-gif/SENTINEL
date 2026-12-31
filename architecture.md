# SENTINEL Architecture Overview

1. **Telemetry Ingestion & Preprocessing** (`backend/sentinel_nids.py`): Drops IP/ID identifiers, replaces `NaN`/`Inf`, applies `log1p` to skewed features, and standardizes with `StandardScaler`.
2. **Hybrid Neural Classifier** (`SentinelNIDS`): Two 1D-CNN blocks extract local feature correlations, a 2-layer Bidirectional LSTM models sequence context, and `AttentionPooling` weights salient steps before classification into 5 traffic classes.
3. **Email & URL Security Verifiers** (`backend/verifiers.py`): Provides syntax, disposable-domain, and entropy checks for emails, plus SQLi/XSS/traversal/TLD/entropy scanning for owned and external websites.
4. **API & HTML Frontend** (`backend/app.py`, `frontend/index.html`): FastAPI endpoints with CORS enabled, paired with an interactive HTML dashboard that includes automatic client-side fallback when the API server is not running.
