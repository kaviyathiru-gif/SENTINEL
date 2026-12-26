# SENTINEL Enterprise Security Console

A polished, responsive SENTINEL console based on the uploaded project report. The dashboard is hidden behind a mandatory email OTP screen.

## What is included
- Enterprise dashboard with flash-style startup sequence, optional sound effects, live event stream and threat charts.
- Five report classes: Normal, DDoS/Flood, Web SQLi/XSS, Port Scan, LLM Abuse.
- FastAPI backend with telemetry scoring endpoint, alert history and health endpoint.
- Browser geolocation capture only after an explicit user click and browser permission.
- Mandatory email OTP entry gate before the dashboard is displayed; OTP delivery and verification use the backend SMTP endpoint. Never asks for a Gmail password.
- Optional real PyTorch model loader using `sentinel_best.pt` and `scaler.pkl`.

## Important implementation truth
The report describes a trained CNN-BiLSTM-Attention model and reports 97.5% holdout accuracy, but this ZIP does not contain your actual trained weights or scaler. Until you add those two artifacts, the backend uses a clearly-labelled **DEMO heuristic** scorer. Do not present demo scores as measured model performance. The live dashboard simulates incoming events until a real gateway sends telemetry to the API.

Geolocation is an optional browser permission flow, not covert tracking. Gmail verification requires an SMTP account/app password or an email provider; configure it before enabling real OTP delivery.

## Browser-only GitHub workflow
You can edit and commit the frontend files directly in the GitHub website; no desktop editor or PowerShell is required. GitHub Pages can host the static frontend, but it cannot run the FastAPI backend or send SMTP email. Deploy the `backend/` folder to a Python-capable cloud host (for example Render) and configure the environment variables there.

After the backend is deployed, replace the example `https://YOUR-SENTINEL-BACKEND.onrender.com` in `frontend/app.js` with your real backend URL, or enter the deployed URL in the dashboard settings.

## Configure Gmail OTP
In `backend/.env`, set:
- `SMTP_HOST=smtp.gmail.com`
- `SMTP_PORT=587`
- `SMTP_USER=your-sender@gmail.com`
- `SMTP_PASSWORD=your-16-character-google-app-password`
- `SMTP_FROM=your-sender@gmail.com`

Use a Google **App Password** with 2-Step Verification enabled. Do not use your normal Gmail password. Keep `.env` private and never commit it to GitHub. If SMTP is not configured, OTP endpoint returns a configuration error rather than pretending an email was sent.

## Add the actual trained model
Copy the report's trained artifacts into `backend/checkpoints/`:
- `sentinel_best.pt`
- `scaler.pkl`

Set `SENTINEL_MODEL_ENABLED=true` in `.env`. The model adapter follows the report's feature scaler + 1D-CNN + BiLSTM + attention inference flow. The scaler metadata must contain `scaler` and `cols`, matching the report's Appendix 2.

## API endpoints
- `GET /api/health`
- `GET /api/alerts`
- `POST /api/telemetry/score`
- `POST /api/auth/request-otp`
- `POST /api/auth/verify-otp`

Example telemetry:
```json
{
  "source": "web-gateway",
  "endpoint": "/v1/chat/completions",
  "features": {
    "flow_duration": 1.2,
    "total_fwd_bytes": 4200,
    "total_bwd_bytes": 800,
    "bytes_per_sec": 1800,
    "llm_tokens_per_min": 120,
    "payload_length": 340,
    "request_entropy": 4.2,
    "failed_auth": 0,
    "syn_ratio": 0.1,
    "request_rate": 8
  }
}
```

## Deployment architecture
- Frontend: GitHub Pages / Vercel static hosting.
- Backend: Render / Railway / AWS / on-premise Python service.
- Set `API_BASE` in frontend settings to the deployed backend URL.
- Configure CORS allowlist in backend environment (`CORS_ORIGINS`).
- Configure SMTP secrets in backend hosting environment, not in frontend code.

A static GitHub Pages site cannot securely run FastAPI, access server-side model weights, or send SMTP mail. Deploy the backend separately and connect it via `API_BASE`.

## Email gate security note
The browser hides the dashboard until the backend confirms the OTP. This is a user-interface access gate, not complete production authentication: the API endpoints are not yet protected by a signed session/token. Before using this to protect sensitive enterprise data, add server-side session authentication and authorization to every protected API route. OTP records are currently held in backend memory, so a backend restart clears pending codes.

## Safety
This is a defensive monitoring and educational starter. It does not capture arbitrary network packets by itself, block traffic on an enterprise network, or integrate with a reverse proxy until you connect authorized telemetry and enforcement adapters.
