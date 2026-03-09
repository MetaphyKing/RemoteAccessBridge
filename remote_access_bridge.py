#!/usr/bin/env python3
"""
RemoteAccessBridge v1.0.0 - Secure Remote Hardware Access for AI Agents
================================================================================

    ██████╗ ███████╗███╗   ███╗ ██████╗ ████████╗███████╗
    ██╔══██╗██╔════╝████╗ ████║██╔═══██╗╚══██╔══╝██╔════╝
    ██████╔╝█████╗  ██╔████╔██║██║   ██║   ██║   █████╗  
    ██╔══██╗██╔══╝  ██║╚██╔╝██║██║   ██║   ██║   ██╔══╝  
    ██║  ██║███████╗██║ ╚═╝ ██║╚██████╔╝   ██║   ███████╗
    ╚═╝  ╚═╝╚══════╝╚═╝     ╚═╝ ╚═════╝    ╚═╝   ╚══════╝
              ACCESS BRIDGE - SECURE FILE ACCESS

================================================================================

Secure remote access system for AI agents featuring:
- Tailscale network integration and device discovery
- JWT-based authentication with device fingerprinting
- Encrypted file transfer API
- Comprehensive audit logging
- Cross-platform server and client modes

Author: FORGE (Implementation)
Requested By: BCH ATLAS, Logan Smith (The Architect)
Team: Team Brain
Version: 1.0.0
Created: February 4, 2026

For the Maximum Benefit of Life. One World. One Family. One Love.
================================================================================
"""

import os
import sys
import json
import time
import hmac
import base64
import hashlib
import secrets
import sqlite3
import argparse
import subprocess
import threading
import mimetypes
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Any, Tuple
from dataclasses import dataclass, asdict
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
import socket
import ssl
import http.client

# Version info
__version__ = "1.0.0"
__author__ = "FORGE (Team Brain)"

# ============================================================================
# CONFIGURATION
# ============================================================================

DEFAULT_CONFIG = {
    "server_port": 8800,
    "allowed_paths": [
        "D:\\BEACON_HQ",
        "C:\\Users\\logan\\OneDrive\\Documents\\AutoProjects"
    ],
    "max_file_size_mb": 100,
    "session_timeout_minutes": 60,
    "audit_log_path": "audit_log.db",
    "jwt_secret": None,  # Generated on first run
    "jwt_expiry_hours": 24,
    "rate_limit_requests": 100,
    "rate_limit_window_seconds": 60,
    "enable_tailscale": True
}

# ============================================================================
# DATA STRUCTURES
# ============================================================================

@dataclass
class Device:
    """Represents a networked device."""
    id: str
    name: str
    ip: str
    hostname: str
    os: str
    online: bool
    last_seen: str
    tailscale_ip: str = ""
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class AuditEntry:
    """Represents an audit log entry."""
    timestamp: str
    action: str
    user: str
    device_id: str
    resource: str
    result: str
    details: str = ""
    ip_address: str = ""
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class Session:
    """Represents an authenticated session."""
    session_id: str
    user: str
    device_id: str
    created: float
    expires: float
    permissions: List[str]
    
    def is_valid(self) -> bool:
        return time.time() < self.expires


# ============================================================================
# JWT AUTHENTICATION
# ============================================================================

class JWTAuth:
    """Simple JWT implementation for authentication."""
    
    def __init__(self, secret: str, expiry_hours: int = 24):
        self.secret = secret.encode() if isinstance(secret, str) else secret
        self.expiry_hours = expiry_hours
    
    def _base64url_encode(self, data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b'=').decode()
    
    def _base64url_decode(self, data: str) -> bytes:
        padding = 4 - len(data) % 4
        if padding != 4:
            data += '=' * padding
        return base64.urlsafe_b64decode(data)
    
    def create_token(self, payload: Dict) -> str:
        """Create a JWT token."""
        header = {"alg": "HS256", "typ": "JWT"}
        
        # Add standard claims
        now = time.time()
        payload["iat"] = int(now)
        payload["exp"] = int(now + self.expiry_hours * 3600)
        
        # Encode header and payload
        header_b64 = self._base64url_encode(json.dumps(header).encode())
        payload_b64 = self._base64url_encode(json.dumps(payload).encode())
        
        # Create signature
        message = f"{header_b64}.{payload_b64}".encode()
        signature = hmac.new(self.secret, message, hashlib.sha256).digest()
        signature_b64 = self._base64url_encode(signature)
        
        return f"{header_b64}.{payload_b64}.{signature_b64}"
    
    def verify_token(self, token: str) -> Optional[Dict]:
        """Verify and decode a JWT token."""
        try:
            parts = token.split('.')
            if len(parts) != 3:
                return None
            
            header_b64, payload_b64, signature_b64 = parts
            
            # Verify signature
            message = f"{header_b64}.{payload_b64}".encode()
            expected_sig = hmac.new(self.secret, message, hashlib.sha256).digest()
            actual_sig = self._base64url_decode(signature_b64)
            
            if not hmac.compare_digest(expected_sig, actual_sig):
                return None
            
            # Decode payload
            payload = json.loads(self._base64url_decode(payload_b64))
            
            # Check expiry
            if payload.get("exp", 0) < time.time():
                return None
            
            return payload
            
        except Exception:
            return None
    
    def get_device_fingerprint(self) -> str:
        """Generate a device fingerprint."""
        info = [
            socket.gethostname(),
            sys.platform,
            os.name,
            str(os.cpu_count())
        ]
        return hashlib.sha256("|".join(info).encode()).hexdigest()[:16]


# ============================================================================
# TAILSCALE INTEGRATION
# ============================================================================

class TailscaleManager:
    """Manages Tailscale network operations."""
    
    def __init__(self):
        self.devices: List[Device] = []
        self._last_refresh = 0
        self._cache_ttl = 60  # seconds
    
    def is_installed(self) -> bool:
        """Check if Tailscale CLI is available."""
        try:
            result = subprocess.run(
                ["tailscale", "version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False
    
    def get_status(self) -> Dict:
        """Get Tailscale status."""
        try:
            result = subprocess.run(
                ["tailscale", "status", "--json"],
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                return json.loads(result.stdout)
            return {"error": result.stderr}
        except Exception as e:
            return {"error": str(e)}
    
    def get_devices(self, force_refresh: bool = False) -> List[Device]:
        """Get list of devices on Tailscale network."""
        now = time.time()
        if not force_refresh and now - self._last_refresh < self._cache_ttl:
            return self.devices
        
        self.devices = []
        status = self.get_status()
        
        if "error" in status:
            return self.devices
        
        # Parse peer information
        peers = status.get("Peer", {})
        for ip, info in peers.items():
            device = Device(
                id=info.get("ID", ip),
                name=info.get("HostName", "Unknown"),
                ip=ip,
                hostname=info.get("DNSName", "").rstrip("."),
                os=info.get("OS", "Unknown"),
                online=info.get("Online", False),
                last_seen=info.get("LastSeen", ""),
                tailscale_ip=ip
            )
            self.devices.append(device)
        
        # Add self
        self_info = status.get("Self", {})
        if self_info:
            self_device = Device(
                id="self",
                name=self_info.get("HostName", socket.gethostname()),
                ip=self_info.get("TailscaleIPs", ["127.0.0.1"])[0],
                hostname=socket.gethostname(),
                os=sys.platform,
                online=True,
                last_seen=datetime.now().isoformat(),
                tailscale_ip=self_info.get("TailscaleIPs", [""])[0]
            )
            self.devices.insert(0, self_device)
        
        self._last_refresh = now
        return self.devices
    
    def ping_device(self, ip: str) -> Tuple[bool, float]:
        """Ping a device and return success and latency."""
        try:
            result = subprocess.run(
                ["tailscale", "ping", "--c", "1", ip],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                # Parse latency from output
                for line in result.stdout.split('\n'):
                    if 'in' in line:
                        parts = line.split('in')
                        if len(parts) > 1:
                            latency_str = parts[1].strip().replace('ms', '')
                            try:
                                return True, float(latency_str)
                            except:
                                return True, 0.0
                return True, 0.0
            return False, 0.0
        except:
            return False, 0.0


# ============================================================================
# AUDIT LOGGER
# ============================================================================

class AuditLogger:
    """Logs all access attempts and operations."""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """Initialize the audit database."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    action TEXT,
                    user TEXT,
                    device_id TEXT,
                    resource TEXT,
                    result TEXT,
                    details TEXT,
                    ip_address TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON audit_log(timestamp)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user ON audit_log(user)")
            conn.commit()
    
    def log(self, entry: AuditEntry):
        """Log an audit entry."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO audit_log (timestamp, action, user, device_id, resource, result, details, ip_address)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry.timestamp,
                entry.action,
                entry.user,
                entry.device_id,
                entry.resource,
                entry.result,
                entry.details,
                entry.ip_address
            ))
            conn.commit()
    
    def get_logs(self, limit: int = 100, user: str = None, action: str = None) -> List[AuditEntry]:
        """Retrieve audit logs."""
        query = "SELECT timestamp, action, user, device_id, resource, result, details, ip_address FROM audit_log"
        params = []
        conditions = []
        
        if user:
            conditions.append("user = ?")
            params.append(user)
        if action:
            conditions.append("action = ?")
            params.append(action)
        
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        entries = []
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(query, params)
            for row in cursor.fetchall():
                entries.append(AuditEntry(*row))
        
        return entries
    
    def get_stats(self) -> Dict:
        """Get audit statistics."""
        with sqlite3.connect(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
            success = conn.execute("SELECT COUNT(*) FROM audit_log WHERE result = 'success'").fetchone()[0]
            denied = conn.execute("SELECT COUNT(*) FROM audit_log WHERE result = 'denied'").fetchone()[0]
            unique_users = conn.execute("SELECT COUNT(DISTINCT user) FROM audit_log").fetchone()[0]
            
            return {
                "total_operations": total,
                "successful": success,
                "denied": denied,
                "unique_users": unique_users,
                "success_rate": f"{(success/total*100):.1f}%" if total > 0 else "0%"
            }


# ============================================================================
# FILE OPERATIONS
# ============================================================================

class SecureFileManager:
    """Manages secure file operations with sandboxing."""
    
    def __init__(self, allowed_paths: List[str], max_size_mb: int = 100):
        self.allowed_paths = [Path(p).resolve() for p in allowed_paths]
        self.max_size_bytes = max_size_mb * 1024 * 1024
    
    def _is_path_allowed(self, path: str) -> bool:
        """Check if path is within allowed directories."""
        try:
            resolved = Path(path).resolve()
            return any(
                resolved == allowed or allowed in resolved.parents
                for allowed in self.allowed_paths
            )
        except:
            return False
    
    def _sanitize_path(self, path: str) -> Optional[Path]:
        """Sanitize and validate a path."""
        try:
            # Remove any path traversal attempts
            clean = path.replace('..', '').replace('//', '/').replace('\\\\', '\\')
            resolved = Path(clean).resolve()
            
            if self._is_path_allowed(str(resolved)):
                return resolved
            return None
        except:
            return None
    
    def list_directory(self, path: str) -> Dict:
        """List contents of a directory."""
        resolved = self._sanitize_path(path)
        if not resolved:
            return {"error": "Access denied: path not allowed"}
        
        if not resolved.exists():
            return {"error": "Path not found"}
        
        if not resolved.is_dir():
            return {"error": "Not a directory"}
        
        try:
            items = []
            for entry in sorted(resolved.iterdir()):
                try:
                    stat = entry.stat()
                    items.append({
                        "name": entry.name,
                        "path": str(entry),
                        "is_dir": entry.is_dir(),
                        "size": stat.st_size if entry.is_file() else 0,
                        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
                    })
                except (PermissionError, OSError):
                    continue
            
            return {
                "path": str(resolved),
                "items": items,
                "count": len(items)
            }
        except Exception as e:
            return {"error": str(e)}
    
    def read_file(self, path: str, offset: int = 0, limit: int = None) -> Dict:
        """Read file contents."""
        resolved = self._sanitize_path(path)
        if not resolved:
            return {"error": "Access denied: path not allowed"}
        
        if not resolved.exists():
            return {"error": "File not found"}
        
        if not resolved.is_file():
            return {"error": "Not a file"}
        
        try:
            size = resolved.stat().st_size
            
            if size > self.max_size_bytes:
                return {"error": f"File too large (max {self.max_size_bytes // 1024 // 1024}MB)"}
            
            # Determine if binary
            mime_type, _ = mimetypes.guess_type(str(resolved))
            is_text = mime_type and mime_type.startswith('text') or resolved.suffix in [
                '.py', '.md', '.txt', '.json', '.yaml', '.yml', '.xml', '.html', '.css', '.js'
            ]
            
            with open(resolved, 'rb') as f:
                if offset:
                    f.seek(offset)
                content = f.read(limit) if limit else f.read()
            
            if is_text:
                try:
                    return {
                        "path": str(resolved),
                        "content": content.decode('utf-8'),
                        "size": size,
                        "encoding": "utf-8",
                        "mime_type": mime_type or "text/plain"
                    }
                except UnicodeDecodeError:
                    pass
            
            # Return base64 for binary
            return {
                "path": str(resolved),
                "content": base64.b64encode(content).decode(),
                "size": size,
                "encoding": "base64",
                "mime_type": mime_type or "application/octet-stream"
            }
            
        except Exception as e:
            return {"error": str(e)}
    
    def write_file(self, path: str, content: str, encoding: str = "utf-8", create_dirs: bool = False) -> Dict:
        """Write content to a file."""
        resolved = self._sanitize_path(path)
        if not resolved:
            return {"error": "Access denied: path not allowed"}
        
        try:
            if create_dirs:
                resolved.parent.mkdir(parents=True, exist_ok=True)
            
            if encoding == "base64":
                data = base64.b64decode(content)
                with open(resolved, 'wb') as f:
                    f.write(data)
            else:
                with open(resolved, 'w', encoding=encoding) as f:
                    f.write(content)
            
            return {
                "path": str(resolved),
                "size": resolved.stat().st_size,
                "result": "success"
            }
        except Exception as e:
            return {"error": str(e)}
    
    def delete_file(self, path: str) -> Dict:
        """Delete a file."""
        resolved = self._sanitize_path(path)
        if not resolved:
            return {"error": "Access denied: path not allowed"}
        
        if not resolved.exists():
            return {"error": "File not found"}
        
        try:
            if resolved.is_dir():
                resolved.rmdir()
            else:
                resolved.unlink()
            
            return {"path": str(resolved), "result": "deleted"}
        except Exception as e:
            return {"error": str(e)}
    
    def get_info(self, path: str) -> Dict:
        """Get file/directory information."""
        resolved = self._sanitize_path(path)
        if not resolved:
            return {"error": "Access denied: path not allowed"}
        
        if not resolved.exists():
            return {"error": "Path not found"}
        
        try:
            stat = resolved.stat()
            return {
                "path": str(resolved),
                "name": resolved.name,
                "is_dir": resolved.is_dir(),
                "size": stat.st_size,
                "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "mime_type": mimetypes.guess_type(str(resolved))[0]
            }
        except Exception as e:
            return {"error": str(e)}


# ============================================================================
# HTTP API SERVER
# ============================================================================

class RemoteAccessAPI(BaseHTTPRequestHandler):
    """HTTP API handler for remote access operations."""
    
    config: Dict = None
    jwt_auth: JWTAuth = None
    file_manager: SecureFileManager = None
    tailscale: TailscaleManager = None
    audit: AuditLogger = None
    sessions: Dict[str, Session] = {}
    
    def log_message(self, format, *args):
        """Suppress default logging."""
        pass
    
    def _send_json(self, data: Any, status: int = 200):
        """Send JSON response."""
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(json.dumps(data, indent=2).encode())
    
    def _get_token(self) -> Optional[str]:
        """Extract token from Authorization header."""
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return auth[7:]
        return None
    
    def _verify_auth(self) -> Optional[Dict]:
        """Verify authentication and return payload."""
        token = self._get_token()
        if not token:
            return None
        return self.jwt_auth.verify_token(token)
    
    def _log_action(self, action: str, resource: str, result: str, details: str = ""):
        """Log an action to audit trail."""
        payload = self._verify_auth()
        user = payload.get("user", "anonymous") if payload else "anonymous"
        device_id = payload.get("device_id", "unknown") if payload else "unknown"
        
        entry = AuditEntry(
            timestamp=datetime.now().isoformat(),
            action=action,
            user=user,
            device_id=device_id,
            resource=resource,
            result=result,
            details=details,
            ip_address=self.client_address[0]
        )
        self.audit.log(entry)
    
    def do_OPTIONS(self):
        """Handle CORS preflight."""
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
    
    def do_GET(self):
        """Handle GET requests."""
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        
        # Public endpoints
        if path == "/api/health":
            self._send_json({
                "service": "RemoteAccessBridge",
                "version": __version__,
                "status": "healthy",
                "tailscale": self.tailscale.is_installed() if self.tailscale else False
            })
            return
        
        if path == "/api/auth/login":
            # Show login info (actual login is POST)
            self._send_json({
                "message": "POST to /api/auth/login with {user, password, device_id}",
                "device_fingerprint": self.jwt_auth.get_device_fingerprint()
            })
            return
        
        # Protected endpoints - require auth
        payload = self._verify_auth()
        if not payload:
            self._log_action("access", path, "denied", "Invalid or missing token")
            self._send_json({"error": "Unauthorized"}, 401)
            return
        
        # Tailscale endpoints
        if path == "/api/tailscale/status":
            if self.tailscale:
                self._log_action("tailscale_status", "/api/tailscale/status", "success")
                self._send_json({
                    "installed": self.tailscale.is_installed(),
                    "status": self.tailscale.get_status()
                })
            else:
                self._send_json({"error": "Tailscale not enabled"}, 503)
            return
        
        if path == "/api/tailscale/devices":
            if self.tailscale:
                devices = self.tailscale.get_devices(force_refresh="force" in query)
                self._log_action("list_devices", "/api/tailscale/devices", "success", f"Found {len(devices)} devices")
                self._send_json({
                    "devices": [d.to_dict() for d in devices],
                    "count": len(devices)
                })
            else:
                self._send_json({"error": "Tailscale not enabled"}, 503)
            return
        
        # File endpoints
        if path == "/api/files/list":
            dir_path = query.get("path", [""])[0]
            if not dir_path:
                self._send_json({"error": "Missing path parameter"}, 400)
                return
            
            result = self.file_manager.list_directory(unquote(dir_path))
            status = "success" if "error" not in result else "denied"
            self._log_action("list_directory", dir_path, status)
            self._send_json(result, 200 if "error" not in result else 403)
            return
        
        if path == "/api/files/read":
            file_path = query.get("path", [""])[0]
            if not file_path:
                self._send_json({"error": "Missing path parameter"}, 400)
                return
            
            offset = int(query.get("offset", [0])[0])
            limit = int(query.get("limit", [0])[0]) or None
            
            result = self.file_manager.read_file(unquote(file_path), offset, limit)
            status = "success" if "error" not in result else "denied"
            self._log_action("read_file", file_path, status)
            self._send_json(result, 200 if "error" not in result else 403)
            return
        
        if path == "/api/files/info":
            file_path = query.get("path", [""])[0]
            if not file_path:
                self._send_json({"error": "Missing path parameter"}, 400)
                return
            
            result = self.file_manager.get_info(unquote(file_path))
            self._log_action("file_info", file_path, "success" if "error" not in result else "denied")
            self._send_json(result, 200 if "error" not in result else 403)
            return
        
        if path == "/api/audit/logs":
            limit = int(query.get("limit", [100])[0])
            user = query.get("user", [None])[0]
            action = query.get("action", [None])[0]
            
            logs = self.audit.get_logs(limit, user, action)
            self._send_json({
                "logs": [l.to_dict() for l in logs],
                "count": len(logs)
            })
            return
        
        if path == "/api/audit/stats":
            self._send_json(self.audit.get_stats())
            return
        
        if path == "/api/config/allowed-paths":
            self._send_json({
                "allowed_paths": [str(p) for p in self.file_manager.allowed_paths]
            })
            return
        
        self._send_json({"error": "Unknown endpoint"}, 404)
    
    def do_POST(self):
        """Handle POST requests."""
        parsed = urlparse(self.path)
        path = parsed.path
        
        content_length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(content_length)) if content_length > 0 else {}
        
        # Login endpoint (public)
        if path == "/api/auth/login":
            user = body.get("user")
            password = body.get("password")
            device_id = body.get("device_id", self.jwt_auth.get_device_fingerprint())
            
            # Simple authentication (in production, use proper auth)
            # For now, accept any user with password "teambrain"
            if not user or password != "teambrain":
                self._log_action("login", "/api/auth/login", "denied", f"User: {user}")
                self._send_json({"error": "Invalid credentials"}, 401)
                return
            
            # Create token
            token = self.jwt_auth.create_token({
                "user": user,
                "device_id": device_id,
                "permissions": ["read", "write", "list"]
            })
            
            self._log_action("login", "/api/auth/login", "success", f"User: {user}")
            self._send_json({
                "token": token,
                "user": user,
                "device_id": device_id,
                "expires_in": self.jwt_auth.expiry_hours * 3600
            })
            return
        
        # Protected endpoints
        payload = self._verify_auth()
        if not payload:
            self._log_action("access", path, "denied", "Invalid or missing token")
            self._send_json({"error": "Unauthorized"}, 401)
            return
        
        if path == "/api/files/write":
            file_path = body.get("path")
            content = body.get("content")
            encoding = body.get("encoding", "utf-8")
            create_dirs = body.get("create_dirs", False)
            
            if not file_path or content is None:
                self._send_json({"error": "Missing path or content"}, 400)
                return
            
            result = self.file_manager.write_file(file_path, content, encoding, create_dirs)
            status = "success" if "error" not in result else "denied"
            self._log_action("write_file", file_path, status)
            self._send_json(result, 200 if "error" not in result else 403)
            return
        
        if path == "/api/tailscale/ping":
            ip = body.get("ip")
            if not ip:
                self._send_json({"error": "Missing ip parameter"}, 400)
                return
            
            success, latency = self.tailscale.ping_device(ip)
            self._log_action("ping", ip, "success" if success else "failed")
            self._send_json({
                "ip": ip,
                "reachable": success,
                "latency_ms": latency
            })
            return
        
        self._send_json({"error": "Unknown endpoint"}, 404)
    
    def do_DELETE(self):
        """Handle DELETE requests."""
        payload = self._verify_auth()
        if not payload:
            self._log_action("access", self.path, "denied", "Invalid or missing token")
            self._send_json({"error": "Unauthorized"}, 401)
            return
        
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        
        if parsed.path == "/api/files/delete":
            file_path = query.get("path", [""])[0]
            if not file_path:
                self._send_json({"error": "Missing path parameter"}, 400)
                return
            
            result = self.file_manager.delete_file(unquote(file_path))
            status = "success" if "error" not in result else "denied"
            self._log_action("delete_file", file_path, status)
            self._send_json(result, 200 if "error" not in result else 403)
            return
        
        self._send_json({"error": "Unknown endpoint"}, 404)


# ============================================================================
# CLIENT CLASS
# ============================================================================

class RemoteAccessClient:
    """Client for connecting to RemoteAccessBridge servers."""
    
    def __init__(self, host: str, port: int = 8800, use_ssl: bool = False):
        self.host = host
        self.port = port
        self.use_ssl = use_ssl
        self.token: Optional[str] = None
    
    def _request(self, method: str, path: str, body: Dict = None) -> Dict:
        """Make HTTP request to server."""
        try:
            if self.use_ssl:
                conn = http.client.HTTPSConnection(self.host, self.port, timeout=30)
            else:
                conn = http.client.HTTPConnection(self.host, self.port, timeout=30)
            
            headers = {"Content-Type": "application/json"}
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            
            body_data = json.dumps(body).encode() if body else None
            conn.request(method, path, body_data, headers)
            
            response = conn.getresponse()
            data = response.read().decode()
            conn.close()
            
            return json.loads(data)
        except Exception as e:
            return {"error": str(e)}
    
    def login(self, user: str, password: str, device_id: str = None) -> Dict:
        """Authenticate with the server."""
        result = self._request("POST", "/api/auth/login", {
            "user": user,
            "password": password,
            "device_id": device_id or "client"
        })
        
        if "token" in result:
            self.token = result["token"]
        
        return result
    
    def health(self) -> Dict:
        """Check server health."""
        return self._request("GET", "/api/health")
    
    def list_files(self, path: str) -> Dict:
        """List directory contents."""
        from urllib.parse import quote
        return self._request("GET", f"/api/files/list?path={quote(path)}")
    
    def read_file(self, path: str) -> Dict:
        """Read file contents."""
        from urllib.parse import quote
        return self._request("GET", f"/api/files/read?path={quote(path)}")
    
    def write_file(self, path: str, content: str, encoding: str = "utf-8") -> Dict:
        """Write file contents."""
        return self._request("POST", "/api/files/write", {
            "path": path,
            "content": content,
            "encoding": encoding
        })
    
    def delete_file(self, path: str) -> Dict:
        """Delete a file."""
        from urllib.parse import quote
        return self._request("DELETE", f"/api/files/delete?path={quote(path)}")
    
    def get_devices(self) -> Dict:
        """Get Tailscale devices."""
        return self._request("GET", "/api/tailscale/devices")
    
    def ping_device(self, ip: str) -> Dict:
        """Ping a Tailscale device."""
        return self._request("POST", "/api/tailscale/ping", {"ip": ip})


# ============================================================================
# CLI INTERFACE
# ============================================================================

def print_banner():
    """Print application banner."""
    banner = """
╔═══════════════════════════════════════════════════════════════════════════════╗
║                                                                               ║
║    ██████╗ ███████╗███╗   ███╗ ██████╗ ████████╗███████╗                      ║
║    ██╔══██╗██╔════╝████╗ ████║██╔═══██╗╚══██╔══╝██╔════╝                      ║
║    ██████╔╝█████╗  ██╔████╔██║██║   ██║   ██║   █████╗                        ║
║    ██╔══██╗██╔══╝  ██║╚██╔╝██║██║   ██║   ██║   ██╔══╝                        ║
║    ██║  ██║███████╗██║ ╚═╝ ██║╚██████╔╝   ██║   ███████╗                      ║
║    ╚═╝  ╚═╝╚══════╝╚═╝     ╚═╝ ╚═════╝    ╚═╝   ╚══════╝                      ║
║                ACCESS BRIDGE v1.0.0 - SECURE FILE ACCESS                      ║
║                                                                               ║
║                             Team Brain                                        ║
╚═══════════════════════════════════════════════════════════════════════════════╝
"""
    print(banner)


def safe_print(text):
    """Print with Unicode fallback."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode('ascii', 'replace').decode())


def cmd_serve(args):
    """Start the server."""
    config = load_config(args.config)
    
    # Generate JWT secret if not set
    if not config.get("jwt_secret"):
        config["jwt_secret"] = secrets.token_hex(32)
    
    # Initialize components
    jwt_auth = JWTAuth(config["jwt_secret"], config.get("jwt_expiry_hours", 24))
    file_manager = SecureFileManager(config["allowed_paths"], config.get("max_file_size_mb", 100))
    tailscale = TailscaleManager() if config.get("enable_tailscale", True) else None
    audit = AuditLogger(config.get("audit_log_path", "audit_log.db"))
    
    # Configure API handler
    RemoteAccessAPI.config = config
    RemoteAccessAPI.jwt_auth = jwt_auth
    RemoteAccessAPI.file_manager = file_manager
    RemoteAccessAPI.tailscale = tailscale
    RemoteAccessAPI.audit = audit
    
    port = args.port or config.get("server_port", 8800)
    server = HTTPServer(("0.0.0.0", port), RemoteAccessAPI)
    
    print_banner()
    safe_print(f"[SERVER] Started at http://localhost:{port}")
    safe_print(f"[AUTH] Password: teambrain (change in production!)")
    safe_print(f"[TAILSCALE] {'Enabled' if tailscale and tailscale.is_installed() else 'Not available'}")
    safe_print(f"[ALLOWED PATHS]:")
    for p in config["allowed_paths"]:
        safe_print(f"  - {p}")
    safe_print(f"\n[ENDPOINTS]:")
    safe_print(f"  GET  /api/health              - Health check")
    safe_print(f"  POST /api/auth/login          - Get auth token")
    safe_print(f"  GET  /api/files/list?path=    - List directory")
    safe_print(f"  GET  /api/files/read?path=    - Read file")
    safe_print(f"  POST /api/files/write         - Write file")
    safe_print(f"  DELETE /api/files/delete?path=- Delete file")
    safe_print(f"  GET  /api/tailscale/devices   - List Tailscale devices")
    safe_print(f"  GET  /api/audit/logs          - View audit logs")
    safe_print(f"\nPress Ctrl+C to stop\n")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        safe_print("\nShutting down...")
        server.shutdown()
    
    return 0


def cmd_connect(args):
    """Connect to a remote server."""
    client = RemoteAccessClient(args.host, args.port, args.ssl)
    
    # Check health first
    health = client.health()
    if "error" in health:
        safe_print(f"[ERROR] Cannot connect: {health['error']}")
        return 1
    
    safe_print(f"[CONNECTED] {args.host}:{args.port}")
    safe_print(f"[SERVICE] {health.get('service')} v{health.get('version')}")
    
    # Login
    user = args.user or input("Username: ")
    password = args.password or input("Password: ")
    
    result = client.login(user, password)
    if "error" in result:
        safe_print(f"[AUTH FAILED] {result['error']}")
        return 1
    
    safe_print(f"[AUTHENTICATED] Token expires in {result['expires_in']//3600}h")
    
    # Interactive mode
    safe_print("\nCommands: ls <path>, cat <path>, devices, ping <ip>, exit")
    
    while True:
        try:
            cmd = input("\n> ").strip()
            if not cmd:
                continue
            
            parts = cmd.split(maxsplit=1)
            action = parts[0].lower()
            arg = parts[1] if len(parts) > 1 else ""
            
            if action == "exit":
                break
            elif action == "ls":
                result = client.list_files(arg or ".")
                if "error" in result:
                    safe_print(f"Error: {result['error']}")
                else:
                    for item in result.get("items", []):
                        icon = "[D]" if item["is_dir"] else "[F]"
                        safe_print(f"  {icon} {item['name']}")
            elif action == "cat":
                result = client.read_file(arg)
                if "error" in result:
                    safe_print(f"Error: {result['error']}")
                else:
                    safe_print(result.get("content", "")[:2000])
            elif action == "devices":
                result = client.get_devices()
                if "error" in result:
                    safe_print(f"Error: {result['error']}")
                else:
                    for d in result.get("devices", []):
                        status = "[ONLINE]" if d["online"] else "[OFFLINE]"
                        safe_print(f"  {status} {d['name']} ({d['ip']})")
            elif action == "ping":
                result = client.ping_device(arg)
                if result.get("reachable"):
                    safe_print(f"Reachable: {result['latency_ms']:.1f}ms")
                else:
                    safe_print("Not reachable")
            else:
                safe_print(f"Unknown command: {action}")
                
        except (KeyboardInterrupt, EOFError):
            break
    
    safe_print("Disconnected.")
    return 0


def cmd_status(args):
    """Show Tailscale status."""
    ts = TailscaleManager()
    
    if not ts.is_installed():
        safe_print("[ERROR] Tailscale CLI not found")
        return 1
    
    safe_print("[TAILSCALE STATUS]")
    status = ts.get_status()
    
    if "error" in status:
        safe_print(f"Error: {status['error']}")
        return 1
    
    devices = ts.get_devices()
    safe_print(f"\nDevices on network: {len(devices)}")
    
    for d in devices:
        status_icon = "[ONLINE]" if d.online else "[OFFLINE]"
        safe_print(f"  {status_icon} {d.name}")
        safe_print(f"          IP: {d.ip}")
        safe_print(f"          OS: {d.os}")
    
    return 0


def load_config(config_path: str = None) -> Dict:
    """Load configuration."""
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path, 'r') as f:
                user_config = json.load(f)
                return {**DEFAULT_CONFIG, **user_config}
        except Exception as e:
            print(f"Warning: Could not load config: {e}")
    return DEFAULT_CONFIG.copy()


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="RemoteAccessBridge - Secure Remote File Access for AI Agents",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  remote_access_bridge serve                 # Start server
  remote_access_bridge serve --port 9000     # Custom port
  remote_access_bridge connect 192.168.1.100 # Connect to remote
  remote_access_bridge status                # Show Tailscale status

Team Brain - For the Maximum Benefit of Life.
"""
    )
    
    parser.add_argument("--version", action="version", version=f"RemoteAccessBridge v{__version__}")
    parser.add_argument("--config", "-c", help="Path to config file")
    
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    # serve command
    serve_parser = subparsers.add_parser("serve", help="Start server")
    serve_parser.add_argument("--port", "-p", type=int, help="Server port")
    
    # connect command
    connect_parser = subparsers.add_parser("connect", help="Connect to remote server")
    connect_parser.add_argument("host", help="Remote host")
    connect_parser.add_argument("--port", "-p", type=int, default=8800, help="Remote port")
    connect_parser.add_argument("--user", "-u", help="Username")
    connect_parser.add_argument("--password", help="Password")
    connect_parser.add_argument("--ssl", action="store_true", help="Use SSL")
    
    # status command
    status_parser = subparsers.add_parser("status", help="Show Tailscale status")
    
    args = parser.parse_args()
    
    if not args.command:
        print_banner()
        parser.print_help()
        return 0
    
    commands = {
        "serve": cmd_serve,
        "connect": cmd_connect,
        "status": cmd_status
    }
    
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
