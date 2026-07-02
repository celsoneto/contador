from abc import ABC, abstractmethod


class BasePlugin(ABC):
    name: str = ""
    description: str = ""

    @abstractmethod
    def render(self) -> None:
        """Render the plugin's Streamlit UI."""
        ...
