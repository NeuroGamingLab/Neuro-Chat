import os
import socket
import subprocess
from urllib.parse import urlparse


def ollama_host_port():
    """Host and port for TCP checks (defaults to localhost:11434)."""
    raw = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").strip()
    if not raw.startswith("http"):
        raw = "http://" + raw
    u = urlparse(raw)
    host = u.hostname or "127.0.0.1"
    port = u.port or 11434
    return host, port


def ollama_base_url():
    """Base URL for LangChain Ollama (no trailing slash)."""
    raw = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").strip()
    if not raw.startswith("http"):
        raw = "http://" + raw
    return raw.rstrip("/")


def check_port(port=None, host=None):
    """Return True if TCP port is open on host (defaults from OLLAMA_HOST)."""
    if host is None or port is None:
        host, port = ollama_host_port()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(5)
            result = sock.connect_ex((host, port))
            return result == 0
    except Exception as e:
        print(f"Error checking port: {e}")
        return False


def check_curl_response(port):
    try:
        result = subprocess.run(['curl', f'localhost:{port}'], capture_output=True, text=True)
        if result.returncode == 0:
            return True, result.stdout
        else:
            return False, result.stderr
    except Exception as e:
        print(f"Error executing curl: {e}")
        return False, str(e)
