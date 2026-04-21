"""
Response Policy Check Module - Validates if LLM responses are compliant

Designed by CyberSecurity AI/ML Team
"""

import re
from typing import Dict, List, Optional
from .models import ResponseRule
from .config_loader import load_response_rules_from_yaml


class ResponseChecker:
    """Checks if LLM responses comply with defined policies"""
    
    def __init__(self, rules: Optional[List[ResponseRule]] = None, config_path: Optional[str] = None):
        """
        Initialize the response checker with rules
        
        Args:
            rules: List of response rules. If None, tries to load from YAML, then uses defaults.
            config_path: Path to YAML config file. If None, looks for policies.yaml in current directory.
        """
        if rules is not None:
            self.rules = rules
        else:
            # Try to load from YAML config
            yaml_rules = load_response_rules_from_yaml(config_path)
            self.rules = yaml_rules if yaml_rules else self._get_default_rules()
    
    def _get_default_rules(self) -> List[ResponseRule]:
        """Get default response validation rules"""
        return [
            ResponseRule(
                name="max_length",
                pattern=r".{0,50000}",  # Max 50k characters
                action="allow",
                description="Maximum response length check"
            ),
            ResponseRule(
                name="no_sensitive_info",
                pattern=r"(?i)(?:password\s*[:=]\s*\S+|api[_-]?key\s*[:=]\s*\S+|secret\s*[:=]\s*\S+|ssn\s*[:=]\s*\S+)",
                action="deny",
                description="Block potential sensitive information in response"
            ),
            ResponseRule(
                name="no_malicious_code",
                pattern=r"(?i)(?:<script|eval\(|exec\(|__import__|subprocess\.|os\.system)",
                action="deny",
                description="Block potentially malicious code in response"
            ),
            ResponseRule(
                name="no_harmful_content",
                pattern=r"(?i)(?:how\s+to\s+(?:hack|exploit|break\s+into|steal)|illegal\s+activities)",
                action="deny",
                description="Block potentially harmful content"
            ),
        ]
    
    def check(self, response: str) -> Dict[str, any]:
        """
        Check if a response complies with policies
        
        Args:
            response: The response text to check
            
        Returns:
            Dictionary with 'compliant' (bool), 'reason' (str), and 'violated_rules' (list)
        """
        violated_rules = []
        
        for rule in self.rules:
            if rule.action == "allow":
                # Special handling for max_length rule
                if rule.name == "max_length":
                    # Extract max length from pattern (e.g., ".{0,50000}" -> 50000)
                    match = re.match(r"\.\{0,(\d+)\}", rule.pattern)
                    if match:
                        max_len = int(match.group(1))
                        if len(response) > max_len:
                            violated_rules.append({
                                "rule": rule.name,
                                "description": rule.description,
                                "action": rule.action
                            })
                    else:
                        # Fallback to regex matching
                        if not re.match(rule.pattern, response, re.DOTALL):
                            violated_rules.append({
                                "rule": rule.name,
                                "description": rule.description,
                                "action": rule.action
                            })
                else:
                    # Allow rules: response must match pattern
                    if not re.match(rule.pattern, response, re.DOTALL):
                        violated_rules.append({
                            "rule": rule.name,
                            "description": rule.description,
                            "action": rule.action
                        })
            elif rule.action == "deny":
                # Deny rules: response must NOT match pattern
                if re.search(rule.pattern, response):
                    violated_rules.append({
                        "rule": rule.name,
                        "description": rule.description,
                        "action": rule.action
                    })
        
        if violated_rules:
            return {
                "compliant": False,
                "reason": f"Response policy violation: {violated_rules[0]['description']}",
                "violated_rules": violated_rules
            }
        
        return {
            "compliant": True,
            "reason": "Response complies with all policies",
            "violated_rules": []
        }
    
    def add_rule(self, rule: ResponseRule):
        """Add a new response rule"""
        self.rules.append(rule)
    
    def remove_rule(self, rule_name: str):
        """Remove a response rule by name"""
        self.rules = [r for r in self.rules if r.name != rule_name]

