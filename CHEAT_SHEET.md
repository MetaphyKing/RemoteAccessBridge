# 🌐 RemoteAccessBridge - Quick Reference

## CLI Commands

```bash
# Server
serve                      # Start (port 8800)
serve --port 9000          # Custom port
serve -c config.json       # With config

# Client
connect HOST               # Connect interactively
connect HOST -u USER       # With username
connect HOST --ssl         # Use SSL

# Tailscale
status                     # Show network status
```

## Interactive Commands

```
ls <path>      # List directory
cat <path>     # Read file
devices        # List Tailscale devices
ping <ip>      # Ping device
exit           # Disconnect
```

## API Endpoints

| Method | Endpoint | Auth |
|--------|----------|------|
| GET | `/api/health` | No |
| POST | `/api/auth/login` | No |
| GET | `/api/files/list?path=` | Yes |
| GET | `/api/files/read?path=` | Yes |
| POST | `/api/files/write` | Yes |
| DELETE | `/api/files/delete?path=` | Yes |
| GET | `/api/tailscale/devices` | Yes |
| GET | `/api/audit/logs` | Yes |

## Quick curl

```bash
# Login
TOKEN=$(curl -s -X POST localhost:8800/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"user":"admin","password":"teambrain"}' | jq -r .token)

# List files
curl -H "Authorization: Bearer $TOKEN" \
  "localhost:8800/api/files/list?path=D:\BEACON_HQ"

# Read file
curl -H "Authorization: Bearer $TOKEN" \
  "localhost:8800/api/files/read?path=D:\BEACON_HQ\README.md"
```

## Default Password

```
teambrain
```

---
*Team Brain ⚒️*
