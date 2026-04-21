"""
LLM Integration Module - Interface for communicating with external LLM models

Designed by CyberSecurity AI/ML Team
"""

from typing import Dict, Optional, Callable
from abc import ABC, abstractmethod
import json


class LLMProvider(ABC):
    """Abstract base class for LLM providers"""
    
    @abstractmethod
    def generate(self, prompt: str, **kwargs) -> Dict[str, any]:
        """
        Generate a response from the LLM
        
        Args:
            prompt: The input prompt
            **kwargs: Additional parameters for the LLM
            
        Returns:
            Dictionary with 'response' (str), 'success' (bool), and optional metadata
        """
        pass


class MockLLMProvider(LLMProvider):
    """Mock LLM provider for testing without actual API calls"""
    
    def __init__(self):
        self.call_count = 0
    
    def generate(self, prompt: str, **kwargs) -> Dict[str, any]:
        """
        Generate a mock response
        
        Args:
            prompt: The input prompt
            **kwargs: Additional parameters (ignored in mock)
            
        Returns:
            Dictionary with mock response
        """
        self.call_count += 1
        
        # Simple mock response
        mock_response = f"This is a mock response to: {prompt[:50]}..."
        
        return {
            "response": mock_response,
            "success": True,
            "provider": "mock",
            "call_count": self.call_count
        }


class OpenAIProvider(LLMProvider):
    """OpenAI API provider"""
    
    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-3.5-turbo"):
        """
        Initialize OpenAI provider
        
        Args:
            api_key: OpenAI API key (if None, must be set via environment)
            model: Model name to use
        """
        self.api_key = api_key
        self.model = model
        self._client = None
    
    def _get_client(self):
        """Lazy load OpenAI client"""
        if self._client is None:
            try:
                import openai
                if self.api_key:
                    openai.api_key = self.api_key
                self._client = openai
            except ImportError:
                raise ImportError("openai package not installed. Install with: pip install openai")
        return self._client
    
    def generate(self, prompt: str, **kwargs) -> Dict[str, any]:
        """
        Generate a response using OpenAI API
        
        Args:
            prompt: The input prompt
            **kwargs: Additional parameters (temperature, max_tokens, etc.)
            
        Returns:
            Dictionary with response from OpenAI
        """
        try:
            client = self._get_client()
            
            # Use ChatCompletion API
            response = client.ChatCompletion.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                **kwargs
            )
            
            return {
                "response": response.choices[0].message.content,
                "success": True,
                "provider": "openai",
                "model": self.model,
                "usage": dict(response.usage) if hasattr(response, 'usage') else {}
            }
        except Exception as e:
            return {
                "response": "",
                "success": False,
                "error": str(e),
                "provider": "openai"
            }


class LLMIntegration:
    """Manages LLM provider integration"""
    
    def __init__(self, provider: Optional[LLMProvider] = None):
        """
        Initialize LLM integration
        
        Args:
            provider: LLM provider instance. If None, uses MockLLMProvider.
        """
        self.provider = provider or MockLLMProvider()
    
    def generate(self, prompt: str, **kwargs) -> Dict[str, any]:
        """
        Generate a response from the configured LLM
        
        Args:
            prompt: The input prompt
            **kwargs: Additional parameters for the LLM
            
        Returns:
            Dictionary with response and metadata
        """
        return self.provider.generate(prompt, **kwargs)
    
    def set_provider(self, provider: LLMProvider):
        """Set a new LLM provider"""
        self.provider = provider

