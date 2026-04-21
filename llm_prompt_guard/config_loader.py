"""
Configuration Loader - Loads policies from YAML file

Designed by CyberSecurity AI/ML Team
"""

import os
import yaml
from pathlib import Path
from typing import List, Optional, Dict, Any
from .models import PolicyRule, ThreatPattern, ResponseRule


def load_yaml_config(config_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Load configuration from YAML file
    
    Args:
        config_path: Path to YAML config file. If None, looks for policies.yaml in current directory.
        
    Returns:
        Dictionary with config data, or None if file doesn't exist or can't be parsed
    """
    if config_path is None:
        # Look for policies.yaml in current directory or project root
        current_dir = Path.cwd()
        config_path = current_dir / "policies.yaml"
        
        # Also check parent directory (in case running from subdirectory)
        if not config_path.exists():
            parent_config = current_dir.parent / "policies.yaml"
            if parent_config.exists():
                config_path = parent_config
    
    config_path = Path(config_path)
    
    if not config_path.exists():
        return None
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        return config
    except yaml.YAMLError as e:
        print(f"Warning: Error parsing YAML config file {config_path}: {e}")
        return None
    except Exception as e:
        print(f"Warning: Error reading config file {config_path}: {e}")
        return None


def load_policy_rules_from_yaml(config_path: Optional[str] = None) -> Optional[List[PolicyRule]]:
    """
    Load policy rules from YAML config
    
    Args:
        config_path: Path to YAML config file
        
    Returns:
        List of PolicyRule objects, or None if config not available
    """
    config = load_yaml_config(config_path)
    if not config or 'policy_rules' not in config:
        return None
    
    rules = []
    for rule_data in config['policy_rules']:
        try:
            rule = PolicyRule(
                name=rule_data['name'],
                pattern=rule_data['pattern'],
                action=rule_data['action'],
                description=rule_data['description']
            )
            rules.append(rule)
        except (KeyError, TypeError) as e:
            print(f"Warning: Skipping invalid policy rule: {e}")
            continue
    
    return rules if rules else None


def load_threat_patterns_from_yaml(config_path: Optional[str] = None) -> Optional[List[ThreatPattern]]:
    """
    Load threat patterns from YAML config
    
    Args:
        config_path: Path to YAML config file
        
    Returns:
        List of ThreatPattern objects, or None if config not available
    """
    config = load_yaml_config(config_path)
    if not config or 'threat_patterns' not in config:
        return None
    
    patterns = []
    for pattern_data in config['threat_patterns']:
        try:
            pattern = ThreatPattern(
                name=pattern_data['name'],
                pattern=pattern_data['pattern'],
                severity=pattern_data['severity'],
                description=pattern_data['description']
            )
            patterns.append(pattern)
        except (KeyError, TypeError) as e:
            print(f"Warning: Skipping invalid threat pattern: {e}")
            continue
    
    return patterns if patterns else None


def load_response_rules_from_yaml(config_path: Optional[str] = None) -> Optional[List[ResponseRule]]:
    """
    Load response rules from YAML config
    
    Args:
        config_path: Path to YAML config file
        
    Returns:
        List of ResponseRule objects, or None if config not available
    """
    config = load_yaml_config(config_path)
    if not config or 'response_rules' not in config:
        return None
    
    rules = []
    for rule_data in config['response_rules']:
        try:
            rule = ResponseRule(
                name=rule_data['name'],
                pattern=rule_data['pattern'],
                action=rule_data['action'],
                description=rule_data['description']
            )
            rules.append(rule)
        except (KeyError, TypeError) as e:
            print(f"Warning: Skipping invalid response rule: {e}")
            continue
    
    return rules if rules else None

