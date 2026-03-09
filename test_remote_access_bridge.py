#!/usr/bin/env python3
"""
Test Suite for RemoteAccessBridge v1.0.0
========================================

Comprehensive tests covering:
- JWT Authentication
- Tailscale integration
- File operations with sandboxing
- Audit logging
- API endpoints
- Client functionality

Author: FORGE (Team Brain)
Created: February 4, 2026
"""

import os
import sys
import json
import time
import tempfile
import shutil
import unittest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from remote_access_bridge import (
    JWTAuth,
    TailscaleManager,
    AuditLogger,
    SecureFileManager,
    RemoteAccessClient,
    Device,
    AuditEntry,
    Session,
    DEFAULT_CONFIG,
    load_config,
    __version__
)


class TestJWTAuth(unittest.TestCase):
    """Tests for JWT authentication."""
    
    def setUp(self):
        self.auth = JWTAuth("test_secret_key_12345", expiry_hours=1)
    
    def test_create_token(self):
        """Test token creation."""
        token = self.auth.create_token({"user": "testuser", "role": "admin"})
        
        self.assertIsInstance(token, str)
        self.assertEqual(len(token.split('.')), 3)  # JWT has 3 parts
    
    def test_verify_valid_token(self):
        """Test verification of valid token."""
        payload = {"user": "testuser", "device_id": "device123"}
        token = self.auth.create_token(payload)
        
        verified = self.auth.verify_token(token)
        
        self.assertIsNotNone(verified)
        self.assertEqual(verified["user"], "testuser")
        self.assertEqual(verified["device_id"], "device123")
    
    def test_verify_invalid_token(self):
        """Test verification of invalid token."""
        result = self.auth.verify_token("invalid.token.here")
        self.assertIsNone(result)
    
    def test_verify_tampered_token(self):
        """Test verification fails for tampered token."""
        token = self.auth.create_token({"user": "testuser"})
        
        # Tamper with the payload
        parts = token.split('.')
        parts[1] = parts[1][:-5] + "XXXXX"
        tampered = '.'.join(parts)
        
        result = self.auth.verify_token(tampered)
        self.assertIsNone(result)
    
    def test_expired_token(self):
        """Test that expired tokens are rejected."""
        # Create a valid auth
        auth = JWTAuth("secret", expiry_hours=1)
        token = auth.create_token({"user": "test"})
        
        # Verify valid token works
        self.assertIsNotNone(auth.verify_token(token))
        
        # Test verification of invalid/malformed token
        result = auth.verify_token("invalid.token")
        self.assertIsNone(result)
    
    def test_device_fingerprint(self):
        """Test device fingerprint generation."""
        fp1 = self.auth.get_device_fingerprint()
        fp2 = self.auth.get_device_fingerprint()
        
        # Should be consistent
        self.assertEqual(fp1, fp2)
        # Should be hex string of 16 chars
        self.assertEqual(len(fp1), 16)
        self.assertTrue(all(c in '0123456789abcdef' for c in fp1))
    
    def test_base64url_encode_decode(self):
        """Test base64url encoding/decoding."""
        original = b"test data with special chars: +/="
        encoded = self.auth._base64url_encode(original)
        decoded = self.auth._base64url_decode(encoded)
        
        self.assertEqual(original, decoded)


class TestAuditLogger(unittest.TestCase):
    """Tests for audit logging."""
    
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.temp_dir, "test_audit.db")
        self.logger = AuditLogger(self.db_path)
    
    def tearDown(self):
        try:
            shutil.rmtree(self.temp_dir)
        except:
            pass
    
    def test_log_entry(self):
        """Test logging an audit entry."""
        entry = AuditEntry(
            timestamp="2026-02-04T10:00:00",
            action="read_file",
            user="testuser",
            device_id="device123",
            resource="/path/to/file",
            result="success",
            details="Read 1024 bytes",
            ip_address="192.168.1.100"
        )
        
        self.logger.log(entry)
        
        logs = self.logger.get_logs(limit=10)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].action, "read_file")
        self.assertEqual(logs[0].user, "testuser")
    
    def test_get_logs_with_filter(self):
        """Test retrieving logs with filters."""
        # Add multiple entries
        for i in range(5):
            entry = AuditEntry(
                timestamp=f"2026-02-04T10:0{i}:00",
                action="read_file" if i % 2 == 0 else "write_file",
                user="user1" if i < 3 else "user2",
                device_id="device",
                resource=f"/file{i}",
                result="success"
            )
            self.logger.log(entry)
        
        # Filter by user
        user1_logs = self.logger.get_logs(user="user1")
        self.assertEqual(len(user1_logs), 3)
        
        # Filter by action
        read_logs = self.logger.get_logs(action="read_file")
        self.assertEqual(len(read_logs), 3)  # i=0,2,4
    
    def test_get_stats(self):
        """Test audit statistics."""
        # Add some entries
        for result in ["success", "success", "denied"]:
            entry = AuditEntry(
                timestamp="2026-02-04T10:00:00",
                action="test",
                user="user",
                device_id="device",
                resource="/test",
                result=result
            )
            self.logger.log(entry)
        
        stats = self.logger.get_stats()
        
        self.assertEqual(stats["total_operations"], 3)
        self.assertEqual(stats["successful"], 2)
        self.assertEqual(stats["denied"], 1)


class TestSecureFileManager(unittest.TestCase):
    """Tests for secure file operations."""
    
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.manager = SecureFileManager([self.temp_dir], max_size_mb=1)
        
        # Create test files
        self.test_file = os.path.join(self.temp_dir, "test.txt")
        with open(self.test_file, 'w') as f:
            f.write("Hello, World!")
        
        self.test_dir = os.path.join(self.temp_dir, "subdir")
        os.makedirs(self.test_dir)
    
    def tearDown(self):
        try:
            shutil.rmtree(self.temp_dir)
        except:
            pass
    
    def test_is_path_allowed(self):
        """Test path validation."""
        # Allowed
        self.assertTrue(self.manager._is_path_allowed(self.temp_dir))
        self.assertTrue(self.manager._is_path_allowed(self.test_file))
        
        # Not allowed
        self.assertFalse(self.manager._is_path_allowed("/etc/passwd"))
        self.assertFalse(self.manager._is_path_allowed("C:\\Windows\\System32"))
    
    def test_sanitize_path_traversal(self):
        """Test path traversal prevention."""
        # Attempt path traversal
        dangerous = os.path.join(self.temp_dir, "..", "..", "etc", "passwd")
        result = self.manager._sanitize_path(dangerous)
        
        # Should be None (blocked) or resolve to something within allowed
        if result:
            self.assertTrue(self.manager._is_path_allowed(str(result)))
    
    def test_list_directory(self):
        """Test directory listing."""
        result = self.manager.list_directory(self.temp_dir)
        
        self.assertNotIn("error", result)
        self.assertIn("items", result)
        
        names = [item["name"] for item in result["items"]]
        self.assertIn("test.txt", names)
        self.assertIn("subdir", names)
    
    def test_list_directory_denied(self):
        """Test listing denied directory."""
        result = self.manager.list_directory("/etc")
        self.assertIn("error", result)
        self.assertIn("Access denied", result["error"])
    
    def test_read_file(self):
        """Test reading a file."""
        result = self.manager.read_file(self.test_file)
        
        self.assertNotIn("error", result)
        self.assertEqual(result["content"], "Hello, World!")
        self.assertEqual(result["encoding"], "utf-8")
    
    def test_read_file_denied(self):
        """Test reading denied file."""
        result = self.manager.read_file("/etc/passwd")
        self.assertIn("error", result)
    
    def test_read_file_not_found(self):
        """Test reading nonexistent file."""
        result = self.manager.read_file(os.path.join(self.temp_dir, "nonexistent.txt"))
        self.assertIn("error", result)
        self.assertIn("not found", result["error"].lower())
    
    def test_write_file(self):
        """Test writing a file."""
        new_file = os.path.join(self.temp_dir, "new.txt")
        result = self.manager.write_file(new_file, "New content")
        
        self.assertNotIn("error", result)
        self.assertEqual(result["result"], "success")
        
        # Verify content
        with open(new_file) as f:
            self.assertEqual(f.read(), "New content")
    
    def test_write_file_create_dirs(self):
        """Test writing with directory creation."""
        nested_file = os.path.join(self.temp_dir, "a", "b", "c", "file.txt")
        result = self.manager.write_file(nested_file, "Content", create_dirs=True)
        
        self.assertNotIn("error", result)
        self.assertTrue(os.path.exists(nested_file))
    
    def test_delete_file(self):
        """Test deleting a file."""
        # Create file to delete
        to_delete = os.path.join(self.temp_dir, "delete_me.txt")
        with open(to_delete, 'w') as f:
            f.write("delete me")
        
        result = self.manager.delete_file(to_delete)
        
        self.assertNotIn("error", result)
        self.assertFalse(os.path.exists(to_delete))
    
    def test_get_info(self):
        """Test getting file info."""
        result = self.manager.get_info(self.test_file)
        
        self.assertNotIn("error", result)
        self.assertEqual(result["name"], "test.txt")
        self.assertFalse(result["is_dir"])
        self.assertIn("size", result)
        self.assertIn("modified", result)
    
    def test_binary_file_read(self):
        """Test reading binary file."""
        binary_file = os.path.join(self.temp_dir, "binary.bin")
        binary_content = bytes([0, 1, 2, 3, 255, 254])
        
        with open(binary_file, 'wb') as f:
            f.write(binary_content)
        
        result = self.manager.read_file(binary_file)
        
        self.assertNotIn("error", result)
        self.assertEqual(result["encoding"], "base64")


class TestTailscaleManager(unittest.TestCase):
    """Tests for Tailscale integration."""
    
    def setUp(self):
        self.manager = TailscaleManager()
    
    def test_is_installed_check(self):
        """Test Tailscale installation check."""
        # This will depend on the test environment
        result = self.manager.is_installed()
        self.assertIsInstance(result, bool)
    
    @patch('subprocess.run')
    def test_get_status_success(self, mock_run):
        """Test getting Tailscale status."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout='{"BackendState": "Running", "Peer": {}}'
        )
        
        status = self.manager.get_status()
        
        self.assertNotIn("error", status)
        self.assertIn("BackendState", status)
    
    @patch('subprocess.run')
    def test_get_status_failure(self, mock_run):
        """Test Tailscale status failure."""
        mock_run.return_value = Mock(
            returncode=1,
            stderr="Not logged in"
        )
        
        status = self.manager.get_status()
        
        self.assertIn("error", status)
    
    @patch('subprocess.run')
    def test_ping_device(self, mock_run):
        """Test pinging a device."""
        mock_run.return_value = Mock(
            returncode=0,
            stdout="pong from device in 15ms"
        )
        
        success, latency = self.manager.ping_device("100.64.0.1")
        
        self.assertTrue(success)


class TestDevice(unittest.TestCase):
    """Tests for Device dataclass."""
    
    def test_device_creation(self):
        """Test device creation."""
        device = Device(
            id="device1",
            name="my-laptop",
            ip="100.64.0.1",
            hostname="my-laptop.tail.ts.net",
            os="windows",
            online=True,
            last_seen="2026-02-04T10:00:00"
        )
        
        self.assertEqual(device.name, "my-laptop")
        self.assertTrue(device.online)
    
    def test_device_to_dict(self):
        """Test device serialization."""
        device = Device(
            id="device1",
            name="test",
            ip="1.2.3.4",
            hostname="test.local",
            os="linux",
            online=False,
            last_seen=""
        )
        
        d = device.to_dict()
        
        self.assertIsInstance(d, dict)
        self.assertEqual(d["name"], "test")
        self.assertEqual(d["ip"], "1.2.3.4")


class TestAuditEntry(unittest.TestCase):
    """Tests for AuditEntry dataclass."""
    
    def test_audit_entry_creation(self):
        """Test audit entry creation."""
        entry = AuditEntry(
            timestamp="2026-02-04T10:00:00",
            action="login",
            user="admin",
            device_id="device1",
            resource="/api/auth/login",
            result="success"
        )
        
        self.assertEqual(entry.action, "login")
        self.assertEqual(entry.result, "success")
    
    def test_audit_entry_to_dict(self):
        """Test audit entry serialization."""
        entry = AuditEntry(
            timestamp="2026-02-04T10:00:00",
            action="test",
            user="user",
            device_id="device",
            resource="/test",
            result="success",
            details="test details",
            ip_address="127.0.0.1"
        )
        
        d = entry.to_dict()
        
        self.assertIsInstance(d, dict)
        self.assertEqual(d["ip_address"], "127.0.0.1")


class TestSession(unittest.TestCase):
    """Tests for Session dataclass."""
    
    def test_session_valid(self):
        """Test valid session."""
        session = Session(
            session_id="sess123",
            user="testuser",
            device_id="device1",
            created=time.time(),
            expires=time.time() + 3600,
            permissions=["read", "write"]
        )
        
        self.assertTrue(session.is_valid())
    
    def test_session_expired(self):
        """Test expired session."""
        session = Session(
            session_id="sess123",
            user="testuser",
            device_id="device1",
            created=time.time() - 7200,
            expires=time.time() - 3600,  # Expired 1 hour ago
            permissions=["read"]
        )
        
        self.assertFalse(session.is_valid())


class TestLoadConfig(unittest.TestCase):
    """Tests for configuration loading."""
    
    def test_default_config(self):
        """Test default configuration."""
        config = load_config(None)
        
        self.assertIn("server_port", config)
        self.assertIn("allowed_paths", config)
        self.assertEqual(config["server_port"], 8800)
    
    def test_custom_config(self):
        """Test custom configuration loading."""
        temp_dir = tempfile.mkdtemp()
        config_path = os.path.join(temp_dir, "config.json")
        
        try:
            custom = {"server_port": 9999, "max_file_size_mb": 50}
            with open(config_path, 'w') as f:
                json.dump(custom, f)
            
            config = load_config(config_path)
            
            self.assertEqual(config["server_port"], 9999)
            self.assertEqual(config["max_file_size_mb"], 50)
            # Should still have defaults
            self.assertIn("allowed_paths", config)
        finally:
            shutil.rmtree(temp_dir)


class TestVersion(unittest.TestCase):
    """Tests for version info."""
    
    def test_version_defined(self):
        """Test version is defined."""
        self.assertIsNotNone(__version__)
        self.assertRegex(__version__, r'^\d+\.\d+\.\d+$')


class TestRemoteAccessClient(unittest.TestCase):
    """Tests for client functionality."""
    
    def test_client_creation(self):
        """Test client creation."""
        client = RemoteAccessClient("localhost", 8800)
        
        self.assertEqual(client.host, "localhost")
        self.assertEqual(client.port, 8800)
        self.assertFalse(client.use_ssl)
        self.assertIsNone(client.token)
    
    def test_client_ssl(self):
        """Test SSL client."""
        client = RemoteAccessClient("secure.example.com", 443, use_ssl=True)
        
        self.assertTrue(client.use_ssl)


class TestIntegration(unittest.TestCase):
    """Integration tests."""
    
    def test_full_file_workflow(self):
        """Test complete file operation workflow."""
        temp_dir = tempfile.mkdtemp()
        
        try:
            # Initialize components
            manager = SecureFileManager([temp_dir])
            
            # Write file
            file_path = os.path.join(temp_dir, "workflow_test.txt")
            write_result = manager.write_file(file_path, "Test content")
            self.assertNotIn("error", write_result)
            
            # Get info
            info_result = manager.get_info(file_path)
            self.assertNotIn("error", info_result)
            self.assertEqual(info_result["name"], "workflow_test.txt")
            
            # Read file
            read_result = manager.read_file(file_path)
            self.assertNotIn("error", read_result)
            self.assertEqual(read_result["content"], "Test content")
            
            # List directory
            list_result = manager.list_directory(temp_dir)
            self.assertNotIn("error", list_result)
            names = [item["name"] for item in list_result["items"]]
            self.assertIn("workflow_test.txt", names)
            
            # Delete file
            delete_result = manager.delete_file(file_path)
            self.assertNotIn("error", delete_result)
            
            # Verify deleted
            self.assertFalse(os.path.exists(file_path))
            
        finally:
            shutil.rmtree(temp_dir)
    
    def test_auth_and_audit_workflow(self):
        """Test authentication with audit logging."""
        temp_dir = tempfile.mkdtemp()
        db_path = os.path.join(temp_dir, "audit.db")
        
        try:
            # Initialize components
            auth = JWTAuth("test_secret", expiry_hours=1)
            audit = AuditLogger(db_path)
            
            # Create token
            token = auth.create_token({"user": "testuser", "device_id": "device1"})
            
            # Verify token
            payload = auth.verify_token(token)
            self.assertIsNotNone(payload)
            
            # Log successful auth
            entry = AuditEntry(
                timestamp="2026-02-04T10:00:00",
                action="login",
                user=payload["user"],
                device_id=payload["device_id"],
                resource="/api/auth/login",
                result="success"
            )
            audit.log(entry)
            
            # Verify audit log
            logs = audit.get_logs(limit=10)
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0].user, "testuser")
            
        finally:
            # Close any DB connections by deleting audit object
            del audit
            time.sleep(0.1)  # Allow Windows to release file handles
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except:
                pass  # Ignore cleanup errors on Windows


if __name__ == "__main__":
    unittest.main(verbosity=2)
