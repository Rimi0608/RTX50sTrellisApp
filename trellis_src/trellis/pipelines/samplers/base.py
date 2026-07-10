from typing import *
from abc import ABC, abstractmethod


class Sampler(ABC):
    """
    A base class for samplers.
    """

    @abstractmethod
    def sample(
        self,
        model: Any,
        **kwargs: Any
    ) -> Any:
        """
        Sample from a model.
        """
        pass
    