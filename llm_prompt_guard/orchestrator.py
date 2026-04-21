"""
Orchestrator Module - Main pipeline coordinator for the prompt guard system

Designed by CyberSecurity AI/ML Team
"""

from typing import Dict, Optional, Callable
from .policy_check import PolicyChecker
from .prompt_guard import PromptGuard
from .llm_integration import LLMIntegration, MockLLMProvider
from .response_check import ResponseChecker


class PromptGuardOrchestrator:
    """Main orchestrator that coordinates the entire prompt guard pipeline"""
    
    def __init__(
        self,
        policy_checker: Optional[PolicyChecker] = None,
        prompt_guard: Optional[PromptGuard] = None,
        llm_integration: Optional[LLMIntegration] = None,
        response_checker: Optional[ResponseChecker] = None,
        config_path: Optional[str] = None
    ):
        """
        Initialize the orchestrator with all components
        
        Args:
            policy_checker: Policy checker instance
            prompt_guard: Prompt guard instance
            llm_integration: LLM integration instance
            response_checker: Response checker instance
            config_path: Path to YAML config file. If None, looks for policies.yaml in current directory.
        """
        self.policy_checker = policy_checker or PolicyChecker(config_path=config_path)
        self.prompt_guard = prompt_guard or PromptGuard(config_path=config_path)
        self.llm_integration = llm_integration or LLMIntegration(MockLLMProvider())
        self.response_checker = response_checker or ResponseChecker(config_path=config_path)
    
    def process(self, user_input: str, **llm_kwargs) -> Dict[str, any]:
        """
        Process user input through the complete pipeline
        
        Pipeline:
        1. User Input
        2. Policy Check (Is this allowed?)
        3. Prompt Guard (Is this safe / malicious?)
        4. LLM
        5. Response Policy Check (Is output compliant?)
        6. User
        
        Args:
            user_input: The user's input prompt
            **llm_kwargs: Additional parameters for LLM generation
            
        Returns:
            Dictionary with complete processing results including:
            - success: bool
            - user_input: str
            - policy_check: dict
            - prompt_guard: dict
            - llm_response: dict
            - response_check: dict
            - final_response: str (if successful)
            - error: str (if failed)
        """
        result = {
            "success": False,
            "user_input": user_input,
            "policy_check": None,
            "prompt_guard": None,
            "llm_response": None,
            "response_check": None,
            "final_response": None,
            "error": None
        }
        
        # Step 1: Policy Check
        policy_result = self.policy_checker.check(user_input)
        result["policy_check"] = policy_result
        
        if not policy_result["allowed"]:
            result["error"] = f"Policy check failed: {policy_result['reason']}"
            return result
        
        # Step 2: Prompt Guard
        guard_result = self.prompt_guard.check(user_input)
        result["prompt_guard"] = guard_result
        
        if not guard_result["safe"]:
            result["error"] = f"Prompt guard failed: {guard_result['reason']}"
            return result
        
        # Step 3: LLM Generation
        llm_result = self.llm_integration.generate(user_input, **llm_kwargs)
        result["llm_response"] = llm_result
        
        if not llm_result.get("success", False):
            result["error"] = f"LLM generation failed: {llm_result.get('error', 'Unknown error')}"
            return result
        
        llm_output = llm_result.get("response", "")
        
        # Step 4: Response Policy Check
        response_result = self.response_checker.check(llm_output)
        result["response_check"] = response_result
        
        if not response_result["compliant"]:
            result["error"] = f"Response check failed: {response_result['reason']}"
            return result
        
        # All checks passed
        result["success"] = True
        result["final_response"] = llm_output
        
        return result
    
    def process_safe(self, user_input: str, **llm_kwargs) -> str:
        """
        Process user input and return only the final response (or raise exception)
        
        Args:
            user_input: The user's input prompt
            **llm_kwargs: Additional parameters for LLM generation
            
        Returns:
            The final validated response string
            
        Raises:
            ValueError: If any step in the pipeline fails
        """
        result = self.process(user_input, **llm_kwargs)
        
        if not result["success"]:
            raise ValueError(result["error"])
        
        return result["final_response"]

