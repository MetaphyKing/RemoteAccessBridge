# 📚 RemoteAccessBridge - Examples

Comprehensive examples for all features and use cases.

---

## 🖥️ Server Examples

### Start Server

```bash
# Default port (8800)
python remote_access_bridge.py serve

# Custom port
python remote_access_bridge.py serve --port 9000

# With config file
python remote_access_bridge.py --config myconfig.json serve
```

**Expected Output:**
```
╔═══════════════════════════════════════════════════════════════════════════════╗
║    ██████╗ ███████╗███╗   ███╗ ██████╗ ████████╗███████╗                      ║
║    ██╔══██╗██╔════╝████╗ ████║██╔═══██╗╚══██╔══╝██╔════╝                      ║
║    ██████╔╝█████╗  ██╔████╔██║██║   ██║   ██║   █████╗                        ║
║    ██╔══██╗██╔══╝  ██║╚██╔╝██║██║   ██║   ██║   ██╔══╝                        ║
║    ██║  ██║███████╗██║ ╚═╝ ██║╚██████╔╝   ██║   ███████╗                      ║
║    ╚═╝  ╚═╝╚══════╝╚═╝     ╚═╝ ╚═════╝    ╚═╝   ╚══════╝                      ║
║                ACCESS BRIDGE v1.0.0 - SECURE FILE ACCESS                      ║
╚═══════════════════════════════════════════════════════════════════════════════╝

[SERVER] Started at http://localhost:8800
[AUTH] Password: teambrain (change in production!)
[TAILSCALE] Enabled
[ALLOWED PATHS]:
  - D:\BEACON_HQ
  - C:\Users\logan\OneDrive\Documents\AutoProjects

[ENDPOINTS]:
  GET  /api/health              - Health check
  POST /api/auth/login          - Get auth token
  GET  /api/files/list?path=    - List directory
  GET  /api/files/read?path=    - Read file
  POST /api/files/write         - Write file
  DELETE /api/files/delete?path=- Delete file
  GET  /api/tailscale/devices   - List Tailscale devices
  GET  /api/audit/logs          - View audit logs

Press Ctrl+C to stop
```

---

## 🔐 Authentication Examples

### Login with curl

```bash
# Get token
curl -X POST http://localhost:8800/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"user":"admin","password":"teambrain"}'

# Response:
{
  "token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
  "user": "admin",
  "device_id": "a1b2c3d4e5f6g7h8",
  "expires_in": 86400
}
```

### Use Token in Requests

```bash
# Store token
TOKEN="eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9..."

# Use in request
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8800/api/files/list?path=D:\BEACON_HQ
```

### Python Authentication

```python
from remote_access_bridge import RemoteAccessClient

client = RemoteAccessClient("localhost", 8800)

# Login
result = client.login("admin", "teambrain")
if "token" in result:
    print(f"Authenticated! Token expires in {result['expires_in']}s")
else:
    print(f"Login failed: {result.get('error')}")
```

---

## 📁 File Operation Examples

### List Directory

```bash
# curl
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8800/api/files/list?path=D:\BEACON_HQ"

# Response:
{
  "path": "D:\\BEACON_HQ",
  "items": [
    {"name": "MEMORY_CORE_V2", "is_dir": true, "size": 0},
    {"name": "PROJECTS", "is_dir": true, "size": 0},
    {"name": "README.md", "is_dir": false, "size": 1234}
  ],
  "count": 3
}
```

### Read File

```bash
# curl
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8800/api/files/read?path=D:\BEACON_HQ\README.md"

# Response:
{
  "path": "D:\\BEACON_HQ\\README.md",
  "content": "# BEACON HQ\n\nWelcome to the headquarters...",
  "size": 1234,
  "encoding": "utf-8",
  "mime_type": "text/markdown"
}
```

### Write File

```bash
# curl
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"path":"D:\\BEACON_HQ\\test.txt","content":"Hello from remote!"}' \
  http://localhost:8800/api/files/write

# Response:
{
  "path": "D:\\BEACON_HQ\\test.txt",
  "size": 19,
  "result": "success"
}
```

### Delete File

```bash
curl -X DELETE -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8800/api/files/delete?path=D:\BEACON_HQ\test.txt"
```

### Python File Operations

```python
from remote_access_bridge import RemoteAccessClient

client = RemoteAccessClient("localhost", 8800)
client.login("admin", "teambrain")

# List files
files = client.list_files("D:\\BEACON_HQ")
for item in files.get("items", []):
    icon = "[D]" if item["is_dir"] else "[F]"
    print(f"  {icon} {item['name']}")

# Read file
content = client.read_file("D:\\BEACON_HQ\\README.md")
print(content.get("content", "")[:200])

# Write file
result = client.write_file("D:\\BEACON_HQ\\test.txt", "Hello!")
print(f"Write: {result.get('result')}")

# Delete file
result = client.delete_file("D:\\BEACON_HQ\\test.txt")
print(f"Delete: {result.get('result')}")
```

---

## 🌐 Tailscale Examples

### Check Status

```bash
python remote_access_bridge.py status

# Output:
[TAILSCALE STATUS]

Devices on network: 3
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

### API: List Devices

```bash
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8800/api/tailscale/devices

# Response:
{
  "devices": [
    {
      "id": "self",
      "name": "my-desktop",
      "ip": "100.64.0.1",
      "hostname": "my-desktop.tail.ts.net",
      "os": "windows",
      "online": true
    }
  ],
  "count": 3
}
```

### API: Ping Device

```bash
curl -X POST -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"ip":"100.64.0.2"}' \
  http://localhost:8800/api/tailscale/ping

# Response:
{
  "ip": "100.64.0.2",
  "reachable": true,
  "latency_ms": 12.5
}
```

---

## 📊 Audit Examples

### View Audit Logs

```bash
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8800/api/audit/logs?limit=10"

# Response:
{
  "logs": [
    {
      "timestamp": "2026-02-04T10:30:00",
      "action": "read_file",
      "user": "admin",
      "device_id": "abc123",
      "resource": "D:\\BEACON_HQ\\README.md",
      "result": "success",
      "ip_address": "127.0.0.1"
    }
  ],
  "count": 1
}
```

### View Statistics

```bash
curl -H "Authorization: Bearer $TOKEN" \
  http://localhost:8800/api/audit/stats

# Response:
{
  "total_operations": 150,
  "successful": 145,
  "denied": 5,
  "unique_users": 3,
  "success_rate": "96.7%"
}
```

---

## 🔗 Interactive Client

```bash
# Connect to server
python remote_access_bridge.py connect 192.168.1.100

# Output:
[CONNECTED] 192.168.1.100:8800
[SERVICE] RemoteAccessBridge v1.0.0
Username: admin
Password: ********
[AUTHENTICATED] Token expires in 24h

Commands: ls <path>, cat <path>, devices, ping <ip>, exit

> ls D:\BEACON_HQ
  [D] MEMORY_CORE_V2
  [D] PROJECTS
  [F] README.md

> cat D:\BEACON_HQ\README.md
# BEACON HQ
Welcome to the headquarters...

> devices
  [ONLINE] my-desktop (100.64.0.1)
  [ONLINE] my-laptop (100.64.0.2)

> ping 100.64.0.2
Reachable: 12.5ms

> exit
Disconnected.
```

---

## ⚙️ Configuration Examples

### Minimal Config

```json
{
  "server_port": 8800,
  "allowed_paths": ["D:\\BEACON_HQ"]
}
```

### Full Config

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
  "audit_log_path": "D:\\BEACON_HQ\\logs\\access_audit.db",
  "rate_limit_requests": 100,
  "rate_limit_window_seconds": 60
}
```

---

## 🔒 Security Examples

### Path Traversal Protection

```bash
# This will be BLOCKED:
curl -H "Authorization: Bearer $TOKEN" \
  "http://localhost:8800/api/files/read?path=D:\BEACON_HQ\..\..\Windows\System32\config"

# Response:
{
  "error": "Access denied: path not allowed"
}
```

### Unauthorized Access

```bash
# Without token - BLOCKED:
curl http://localhost:8800/api/files/list?path=D:\BEACON_HQ

# Response:
{
  "error": "Unauthorized"
}
```

---

## 🔄 Running as Service

### Windows PowerShell

```powershell
# Background job
Start-Job -ScriptBlock {
    cd "C:\Users\logan\OneDrive\Documents\AutoProjects\RemoteAccessBridge"
    python remote_access_bridge.py serve
} -Name "RemoteAccessBridge"

# Check status
Get-Job -Name "RemoteAccessBridge"

# Stop
Stop-Job -Name "RemoteAccessBridge"
```

### Linux/WSL

```bash
# Using nohup
nohup python remote_access_bridge.py serve > bridge.log 2>&1 &

# Using screen
screen -S bridge
python remote_access_bridge.py serve
# Ctrl+A, D to detach
```

---

**For the Maximum Benefit of Life.**
**One World. One Family. One Love.** 🔆⚒️🔗
