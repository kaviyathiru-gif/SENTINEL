# SENTINEL: ML/DL Based Network Intrusion Detection System

A software-only Network Intrusion Detection System (NIDS) built with **PyTorch**, **FastAPI**, and a **standalone HTML/CSS/JS frontend** to protect enterprise websites and LLM inference gateways against emerging cyber threats.

## Features
- **Hybrid PyTorch Architecture (`SentinelNIDS`)**: 1D-CNN + Bidirectional LSTM + Self-Attention pooling for multi-class traffic classification (`Normal`, `DDoS/Flood`, `Web SQLi/XSS`, `Port Scan`, `LLM Abuse`).
- **Real-Time Email Verification & Stream Monitor**: Syntax validation, disposable domain detection, MX/SPF/DMARC heuristic checks, batch verification, and live streaming telemetry.
- **Website & URL Malicious Activity Scanner**: Detects SQLi, XSS, path traversal, phishing patterns, high-entropy payloads, and suspicious TLDs with risk scoring.
- **Interactive HTML Frontend**: Dark black-and-purple cybersecurity dashboard (`frontend/index.html`) with live traffic stream, threat simulator, Chart.js metrics, and 5x5 confusion matrix.
- **FastAPI Backend**: REST endpoints for flow prediction, email verification, and URL scanning.

## Repository Structure
```text
sentinel-nids/
├── backend/
│   ├── __init__.py
│   ├── sentinel_nids.py
│   ├── verifiers.py
│   └── app.py
├── frontend/
│   └── index.html
├── tests/
│   └── test_sentinel.py
├── docs/
│   └── architecture.md
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md
```

## Quick Start
```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Run unit tests
pytest

# Start FastAPI server
uvicorn backend.app:app --reload --host 0.0.0.0 --port 8000
```
Open `frontend/index.html` in your browser (or serve it via FastAPI/static server) to view the dashboard.

## Notes
- This repository is software-only (no hardware/IoT dependencies).
- Synthetic/sample telemetry is used for demo purposes when no trained checkpoint (`checkpoints/sentinel_best.pt`) is present.
