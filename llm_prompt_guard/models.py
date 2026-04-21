"""
Data models for LLM Prompt Guard

Designed by CyberSecurity AI/ML Team
"""

from dataclasses import dataclass


@dataclass
class PolicyRule:
    """Represents a single policy rule"""
    name: str
    pattern: str
    action: str  # 'allow' or 'deny'
    description: str


@dataclass
class ThreatPattern:
    """Represents a threat detection pattern"""
    name: str
    pattern: str
    severity: str  # 'low', 'medium', 'high', 'critical'
    description: str


@dataclass
class ResponseRule:
    """Represents a response validation rule"""
    name: str
    pattern: str
    action: str  # 'allow' or 'deny'
    description: str

