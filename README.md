# NTMS Azure AI Gateway PoC

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2Fsanjayntms%2FAIGatewayPoC%2Fmain%2Fazuredeploy.json)

A Google Gemini-style web chat interface with **NTMS** branding that lets you switch between **Azure AI Gateway** and **Direct Azure AI Foundry / Azure OpenAI**, deployed on a low-cost Ubuntu VM (`Standard_B1s`) directly from GitHub via an ARM template (`azuredeploy.json`).

## Features

- **Google Gemini-Style Chat UI**: Dark/light theme, conversation sidebar, starter prompt cards, markdown/code formatting, and per-response latency & token telemetry.
- **Route Mode Switcher**: Switch between **AI Gateway** and **Direct Foundry** at any time in the header.
- **Admin Settings Panel**: Add, edit, activate, delete, and test multiple **AI Gateway** and **Direct Foundry** profiles (URL, API key, model alias / deployment name) without restarting the VM.
- **Deployment-Time Login**: Protected by a username and password configured during ARM deployment (`webUsername` / `webPassword`).
- **Low-Cost VM Deployment**: Single-click ARM template (`Standard_B1s`, Nginx + Uvicorn systemd service).

## Deploy to Azure from GitHub

1. Create your **Azure AI Gateway** and **Azure AI Foundry** resources in the Azure Portal.
2. Click the **Deploy to Azure** button above (uses [`azuredeploy.json`](azuredeploy.json) from `https://github.com/sanjayntms/AIGatewayPoC.git`).
3. Fill in:
   - `vmSize`: `Standard_B1s` (low cost, default)
   - `adminUsername` / `adminPassword`: Linux VM SSH credentials
   - `webUsername` / `webPassword`: Web UI login credentials
4. Once deployment finishes, open the `webAppUrl` output (`http://<vm-dns>`), sign in, and click **Admin Settings** to add your AI Gateway and Direct Foundry URLs & API keys.

## Run Locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Open `http://127.0.0.1:8000` and sign in using `WEB_USERNAME` / `WEB_PASSWORD` from `.env` (defaults to `admin` / `Ntms@2026!`).

## CLI Client & Integration Tests

```powershell
.\.venv\Scripts\python.exe src/aigateway_client.py --mode gateway "Hello"
.\.venv\Scripts\python.exe src/aigateway_client.py --mode direct "Hello"
.\.venv\Scripts\pytest.exe --mode gateway -v
.\.venv\Scripts\pytest.exe --mode direct -v
```
