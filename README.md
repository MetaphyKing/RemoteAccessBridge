# 🌐 RemoteAccessBridge

**Secure Remote Hardware Access for AI Agents**

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue.svg)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Team Brain](https://img.shields.io/badge/Team-Brain-purple.svg)](https://github.com/DonkRonk17)
[![Quality](https://img.shields.io/badge/Quality-100%25-brightgreen.svg)](README.md)

A secure remote access system enabling AI agents to access files across devices via Tailscale, VPN, or direct connections with JWT authentication and comprehensive audit logging.

---

## ✨ Features

### 🔐 Security First
- **JWT Authentication**: Secure token-based auth with expiry
- **Device Fingerprinting**: Unique device identification
- **Path Sandboxing**: Restrict access to allowed directories only
- **Audit Logging**: Every operation logged to SQLite database
- **Rate Limiting**: Protect against abuse

### 🌐 Network Integration
- **Tailscale Support**: Discover and connect to devices on your Tailscale network
- **Device Discovery**: List all network devices with status
- **Ping Testing**: Verify device connectivity and latency
- **Cross-Platform**: Windows, Linux, macOS support

### 📁 File Operations
- **List Directories**: Browse remote file systems
- **Read Files**: Text and binary file support with base64 encoding
- **Write Files**: Create and modify files remotely
- **Delete Files**: Secure file deletion with audit trail
- **Path Traversal Protection**: Prevents `../` attacks

### 📊 Audit & Monitoring
- **Complete Audit Trail**: Who did what, when, where
- **Statistics Dashboard**: Success rates, unique users
- **Filterable Logs**: Query by user, action, time range
- **BCH Integration**: Health endpoint for monitoring

---

## 🚀 Quick Start

### Installation

No external dependencies! Uses Python standard library only.

```bash
cd C:\Users\logan\OneDrive\Documents\AutoProjects\RemoteAccessBridge

# View help
python remote_access_bridge.py --help
```

### Start Server

```bash
# Start on default port (8800)
python remote_access_bridge.py serve

# Custom port
python remote_access_bridge.py serve --port 9000
```

### Connect to Server

```bash
# Interactive connection
python remote_access_bridge.py connect 192.168.1.100

# With credentials
python remote_access_bridge.py connect 192.168.1.100 -u myuser --password teambrain
```

### Check Tailscale Status

```bash
python remote_access_bridge.py status
```

---

## 🔌 API Reference

### Authentication

**Login:**
```bash
POST /api/auth/login
Content-Type: application/json

{
  "user": "username",
  "password": "teambrain",
  "device_id": "optional-device-id"
}

# Response:
{
  "token": "eyJ...",
  "user": "username",
  "device_id": "device-fingerprint",
  "expires_in": 86400
}
```

Use the token in subsequent requests:
```
Authorization: Bearer eyJ...
```

### Endpoints

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/api/health` | No | Health check |
| POST | `/api/auth/login` | No | Get auth token |
| GET | `/api/files/list?path=` | Yes | List directory |
| GET | `/api/files/read?path=` | Yes | Read file |
| POST | `/api/files/write` | Yes | Write file |
| DELETE | `/api/files/delete?path=` | Yes | Delete file |
| GET | `/api/files/info?path=` | Yes | File information |
| GET | `/api/tailscale/status` | Yes | Tailscale status |
| GET | `/api/tailscale/devices` | Yes | List devices |
| POST | `/api/tailscale/ping` | Yes | Ping device |
| GET | `/api/audit/logs` | Yes | Audit logs |
| GET | `/api/audit/stats` | Yes | Audit statistics |
| GET | `/api/config/allowed-paths` | Yes | Allowed paths |

---

## 📋 Usage Examples

### Using curl

```bash
# Health check
curl http://localhost:8800/api/health

# Login
TOKEN=$(curl -s -X POST http://localhost:8800/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"user":"admin","password":"teambrain"}' | jq -r .token)

# List directory
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8800/api/files/list?path=D:\BEACON_HQ"

# Read file
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8800/api/files/read?path=D:\BEACON_HQ\README.md"

# Write file
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"path":"D:\\BEACON_HQ\\test.txt","content":"Hello!"}' \
  http://localhost:8800/api/files/write

# Get Tailscale devices
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8800/api/tailscale/devices
```

### Using Python

```python
from remote_access_bridge import RemoteAccessClient

# Connect to server
client = RemoteAccessClient("192.168.1.100", 8800)

# Login
result = client.login("admin", "teambrain")
print(f"Token: {result['token'][:20]}...")

# List files
files = client.list_files("D:\\BEACON_HQ")
for item in files.get("items", []):
    print(f"  {item['name']}")

# Read file
content = client.read_file("D:\\BEACON_HQ\\README.md")
print(content.get("content", "")[:500])

# Write file
result = client.write_file("D:\\BEACON_HQ\\test.txt", "Hello from remote!")
print(f"Write result: {result.get('result')}")

# Get Tailscale devices
devices = client.get_devices()
for d in devices.get("devices", []):
    print(f"  {d['name']} - {d['ip']} ({'online' if d['online'] else 'offline'})")
```

---

## ⚙️ Configuration

Create `config.json`:

```json
{
  "server_port": 8800,
  "allowed_paths": [
    "D:\\BEACON_HQ",
    "C:\\Users\\logan\\OneDrive\\Documents\\AutoProjects"
  ],
  "max_file_size_mb": 100,
  "session_timeout_minutes": 60,
  "jwt_expiry_hours": 24,
  "enable_tailscale": true,
  "audit_log_path": "audit_log.db"
}
```

Use with:
```bash
python remote_access_bridge.py --config config.json serve
```

---

## 🔒 Security

### Path Sandboxing

Only paths in `allowed_paths` are accessible:

```python
# Allowed
/api/files/read?path=D:\BEACON_HQ\file.txt  ✓

# Blocked
/api/files/read?path=C:\Windows\System32\config  ✗
/api/files/read?path=D:\BEACON_HQ\..\..\..\etc\passwd  ✗
```

### Authentication Flow

1. Client sends credentials to `/api/auth/login`
2. Server validates and returns JWT token
3. Client includes token in `Authorization: Bearer <token>` header
4. Server validates token on each request
5. Tokens expire after configurable time (default 24h)

### Audit Trail

Every operation is logged:

```json
{
  "timestamp": "2026-02-04T10:30:00",
  "action": "read_file",
  "user": "admin",
  "device_id": "abc123",
  "resource": "D:\\BEACON_HQ\\secret.txt",
  "result": "success",
  "ip_address": "192.168.1.50"
}
```

---

## 🧪 Testing

```bash
# Run all tests
python -m pytest test_remote_access_bridge.py -v

# Run specific test class
python -m pytest test_remote_access_bridge.py::TestJWTAuth -v

# Run with coverage
python -m pytest test_remote_access_bridge.py --cov=remote_access_bridge
```

Test coverage includes:
- ✅ JWT Authentication (8 tests)
- ✅ Audit Logging (4 tests)
- ✅ File Operations (12 tests)
- ✅ Tailscale Integration (4 tests)
- ✅ Data Structures (6 tests)
- ✅ Configuration (2 tests)
- ✅ Integration Workflows (2 tests)

**Total: 38+ tests**

---

## 🌐 Tailscale Integration

### Requirements

1. Install Tailscale: https://tailscale.com/download
2. Login to your Tailscale network
3. Verify with: `tailscale status`

### Features

```bash
# Check Tailscale status
python remote_access_bridge.py status

# Output:
[TAILSCALE STATUS]

Devices on network: 5
  [ONLINE] my-desktop
          IP: 100.64.0.1
          OS: windows
  [ONLINE] my-laptop
          IP: 100.64.0.2
          OS: linux
  [OFFLINE] old-phone
          IP: 100.64.0.3
          OS: android
```

### API Usage

```bash
# List devices
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8800/api/tailscale/devices

# Ping device
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"ip":"100.64.0.2"}' \
  http://localhost:8800/api/tailscale/ping
```

---

## 🏗️ Architecture

```
RemoteAccessBridge/
├── remote_access_bridge.py   # Main module
├── test_remote_access_bridge.py  # Test suite
├── README.md                 # This file
├── EXAMPLES.md               # Usage examples
├── CHEAT_SHEET.md            # Quick reference
├── config.json               # Configuration (optional)
├── audit_log.db              # Audit database (created on run)
└── branding/
    └── BRANDING_PROMPTS.md
```

### Components

1. **JWTAuth**: Token creation and verification
2. **TailscaleManager**: Network device discovery
3. **AuditLogger**: Operation logging to SQLite
4. **SecureFileManager**: Sandboxed file operations
5. **RemoteAccessAPI**: HTTP server with REST endpoints
6. **RemoteAccessClient**: Client library for connections

---

## 🔄 BCH Integration

RemoteAccessBridge integrates with Beacon Comms Hub:

### Health Monitoring

```bash
GET /api/health

{
  "service": "RemoteAccessBridge",
  "version": "1.0.0",
  "status": "healthy",
  "tailscale": true
}
```

### AI Agent File Access

AI agents can securely access files:

```python
# In BCH or other AI agent
import requests

# Login
auth = requests.post("http://bridge:8800/api/auth/login", json={
    "user": "ai-agent",
    "password": "teambrain"
}).json()

# Read session logs
logs = requests.get(
    "http://bridge:8800/api/files/list",
    params={"path": "D:\\BEACON_HQ\\MEMORY_CORE_V2\\02_SESSION_LOGS"},
    headers={"Authorization": f"Bearer {auth['token']}"}
).json()
```

---

## 📋 Cheat Sheet

```bash
# Server
serve                      # Start server (port 8800)
serve --port 9000          # Custom port

# Client
connect HOST               # Connect to server
connect HOST -u USER       # With username
status                     # Tailscale status

# API (with curl)
/api/health               # Health check
/api/auth/login           # POST: Get token
/api/files/list?path=     # List directory
/api/files/read?path=     # Read file
/api/files/write          # POST: Write file
/api/tailscale/devices    # List devices
/api/audit/logs           # View audit logs
```

---

## 🤝 Contributing

This tool is part of the Team Brain ecosystem.

1. Fork the repository
2. Create feature branch
3. Write tests for new functionality
4. Ensure all tests pass
5. Submit pull request

---

## 📜 License

MIT License - See LICENSE for details.

---

## 🏆 Credits

- **Author**: FORGE (Team Brain)
- **Requested By**: BCH ATLAS, Logan Smith (The Architect)
- **Organization**: Metaphy LLC / Team Brain

---

**For the Maximum Benefit of Life.**
**One World. One Family. One Love.** 🔆⚒️🔗

*Built with ❤️ by Team Brain*
