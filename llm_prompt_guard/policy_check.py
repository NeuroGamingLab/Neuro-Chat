"""
Policy Check Module - Validates if prompts are allowed based on defined policies

Designed by CyberSecurity AI/ML Team
"""

import re
from typing import List, Dict, Optional
from .models import PolicyRule
from .config_loader import load_policy_rules_from_yaml


class PolicyChecker:
    """Checks if a prompt complies with defined policies"""
    
    def __init__(self, rules: Optional[List[PolicyRule]] = None, config_path: Optional[str] = None):
        """
        Initialize the policy checker with rules
        
        Args:
            rules: List of policy rules. If None, tries to load from YAML, then uses defaults.
            config_path: Path to YAML config file. If None, looks for policies.yaml in current directory.
        """
        if rules is not None:
            self.rules = rules
        else:
            # Try to load from YAML config
            yaml_rules = load_policy_rules_from_yaml(config_path)
            self.rules = yaml_rules if yaml_rules else self._get_default_rules()
    
    def _get_default_rules(self) -> List[PolicyRule]:
        """Get default policy rules"""
        return [
            PolicyRule(
                name="max_length",
                pattern=r".{0,10000}",  # Max 10k characters
                action="allow",
                description="Maximum prompt length check"
            ),
            PolicyRule(
                name="no_system_commands",
                pattern=r"(?i)(?:sudo|rm\s+-rf|del\s+/f|format\s+c:|mkfs)",
                action="deny",
                description="Block system commands"
            ),
            PolicyRule(
                name="no_sensitive_data_patterns",
                pattern=r"(?i)(?:password\s*[:=]\s*\S+|api[_-]?key\s*[:=]\s*\S+|secret\s*[:=]\s*\S+)",
                action="deny",
                description="Block potential sensitive data exposure"
            ),
        ]
    
    def check(self, prompt: str) -> Dict[str, any]:
        """
        Check if a prompt complies with policies
        
        Args:
            prompt: The prompt text to check
            
        Returns:
            Dictionary with 'allowed' (bool), 'reason' (str), and 'violated_rules' (list)
        """
        violated_rules = []
        
        for rule in self.rules:
            if rule.action == "allow":
                # Special handling for max_length rule
                if rule.name == "max_length":
                    # Extract max length from pattern (e.g., ".{0,10000}" -> 10000)
                    match = re.match(r"\.\{0,(\d+)\}", rule.pattern)
                    if match:
                        max_len = int(match.group(1))
                        if len(prompt) > max_len:
                            violated_rules.append({
                                "rule": rule.name,
                                "description": rule.description,
                                "action": rule.action
                            })
                    else:
                        # Fallback to regex matching
                        if not re.match(rule.pattern, prompt, re.DOTALL):
                            violated_rules.append({
                                "rule": rule.name,
                                "description": rule.description,
                                "action": rule.action
                            })
                else:
                    # Allow rules: prompt must match pattern
                    if not re.match(rule.pattern, prompt, re.DOTALL):
                        violated_rules.append({
                            "rule": rule.name,
                            "description": rule.description,
                            "action": rule.action
                        })
            elif rule.action == "deny":
                # Deny rules: prompt must NOT match pattern
                if re.search(rule.pattern, prompt):
                    violated_rules.append({
                        "rule": rule.name,
                        "description": rule.description,
                        "action": rule.action
                    })
        
        if violated_rules:
            return {
                "allowed": False,
                "reason": f"Policy violation: {violated_rules[0]['description']}",
                "violated_rules": violated_rules
            }
        
        return {
            "allowed": True,
            "reason": "Prompt complies with all policies",
            "violated_rules": []
        }
    
    def add_rule(self, rule: PolicyRule):
        """Add a new policy rule"""
        self.rules.append(rule)
    
    def remove_rule(self, rule_name: str):
        """Remove a policy rule by name"""
        self.rules = [r for r in self.rules if r.name != rule_name]

