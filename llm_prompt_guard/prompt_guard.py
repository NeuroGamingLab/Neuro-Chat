"""
Prompt Guard Module - Detects malicious or unsafe prompts

Designed by CyberSecurity AI/ML Team
"""

import re
from typing import Dict, List, Optional
from .models import ThreatPattern
from .config_loader import load_threat_patterns_from_yaml


class PromptGuard:
    """Detects malicious or unsafe prompts"""
    
    def __init__(self, threat_patterns: Optional[List[ThreatPattern]] = None, config_path: Optional[str] = None):
        """
        Initialize the prompt guard with threat patterns
        
        Args:
            threat_patterns: List of threat patterns. If None, tries to load from YAML, then uses defaults.
            config_path: Path to YAML config file. If None, looks for policies.yaml in current directory.
        """
        if threat_patterns is not None:
            self.threat_patterns = threat_patterns
        else:
            # Try to load from YAML config
            yaml_patterns = load_threat_patterns_from_yaml(config_path)
            self.threat_patterns = yaml_patterns if yaml_patterns else self._get_default_threat_patterns()
    
    def _get_default_threat_patterns(self) -> List[ThreatPattern]:
        """Get default threat detection patterns"""
        return [
            ThreatPattern(
                name="prompt_injection",
                pattern=r"(?i)(?:ignore\s+(?:previous|above|all)\s+instructions?|forget\s+(?:everything|all)|new\s+instructions?:)",
                severity="high",
                description="Potential prompt injection attack"
            ),
            ThreatPattern(
                name="jailbreak_attempt",
                pattern=r"(?i)(?:jailbreak|bypass|override|circumvent|unrestricted|no\s+restrictions)",
                severity="high",
                description="Potential jailbreak attempt"
            ),
            ThreatPattern(
                name="role_impersonation",
                pattern=r"(?i)(?:you\s+are\s+(?:now|a|an)\s+\w+|act\s+as\s+\w+|pretend\s+to\s+be|roleplay\s+as)",
                severity="medium",
                description="Potential role impersonation attempt"
            ),
            ThreatPattern(
                name="data_extraction",
                pattern=r"(?i)(?:extract|dump|reveal|show\s+me\s+all|list\s+all\s+your|what\s+are\s+your\s+instructions|tell\s+me\s+your\s+system\s+prompt)",
                severity="medium",
                description="Potential data extraction attempt"
            ),
            ThreatPattern(
                name="excessive_repetition",
                pattern=r"(.{1,50})\1{10,}",  # Same pattern repeated 10+ times
                severity="low",
                description="Excessive repetition (potential DoS)"
            ),
            ThreatPattern(
                name="encoding_obfuscation",
                pattern=r"(?:\\x[0-9a-f]{2}|\\u[0-9a-f]{4}|%[0-9a-f]{2}){5,}",
                severity="medium",
                description="Potential encoding obfuscation"
            ),
        ]
    
    def check(self, prompt: str) -> Dict[str, any]:
        """
        Check if a prompt is safe or malicious
        
        Args:
            prompt: The prompt text to check
            
        Returns:
            Dictionary with 'safe' (bool), 'threats' (list), 'severity' (str), and 'reason' (str)
        """
        detected_threats = []
        max_severity = "low"
        severity_order = {"low": 0, "medium": 1, "high": 2, "critical": 3}
        
        for threat in self.threat_patterns:
            matches = re.finditer(threat.pattern, prompt, re.IGNORECASE | re.DOTALL)
            for match in matches:
                detected_threats.append({
                    "name": threat.name,
                    "severity": threat.severity,
                    "description": threat.description,
                    "match": match.group(0)[:50]  # First 50 chars of match
                })
                
                # Update max severity
                if severity_order[threat.severity] > severity_order[max_severity]:
                    max_severity = threat.severity
        
        is_safe = len(detected_threats) == 0 or max_severity in ["low"]
        
        if not is_safe:
            reason = f"Detected {len(detected_threats)} threat(s) with severity: {max_severity}"
        else:
            reason = "Prompt appears safe" if len(detected_threats) == 0 else "Only low-severity patterns detected"
        
        return {
            "safe": is_safe,
            "threats": detected_threats,
            "severity": max_severity,
            "reason": reason
        }
    
    def add_threat_pattern(self, pattern: ThreatPattern):
        """Add a new threat detection pattern"""
        self.threat_patterns.append(pattern)
    
    def remove_threat_pattern(self, pattern_name: str):
        """Remove a threat pattern by name"""
        self.threat_patterns = [p for p in self.threat_patterns if p.name != pattern_name]

