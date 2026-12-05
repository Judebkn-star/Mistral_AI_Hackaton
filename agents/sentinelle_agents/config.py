"""Réglages lus dans l'environnement (fichier .env à la racine du dépôt)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(path: Path | None = None) -> None:
    """Charge .env sans dépendance. Ne remplace jamais une variable déjà définie."""
    path = path or Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _price(name: str) -> float:
    return float(os.environ.get(name, "0") or 0)


@dataclass
class Settings:
    # Les noms exacts des modèles se règlent dans .env (voir .env.example).
    large_model: str = "mistral-large-latest"
    small_model: str = "mistral-small-latest"
    # Prix en USD par million de jetons. À remplir avec les prix de Mistral (tâche Python, 13h00).
    prices: dict[str, tuple[float, float]] = field(default_factory=dict)
    max_rounds: int = 2
    max_tool_steps: int = 8

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        s = cls(
            large_model=os.environ.get("MISTRAL_LARGE_MODEL", "mistral-large-latest"),
            small_model=os.environ.get("MISTRAL_SMALL_MODEL", "mistral-small-latest"),
            max_rounds=int(os.environ.get("DEBATE_MAX_ROUNDS", "2")),
        )
        s.prices = {
            s.large_model: (_price("PRICE_LARGE_IN"), _price("PRICE_LARGE_OUT")),
            s.small_model: (_price("PRICE_SMALL_IN"), _price("PRICE_SMALL_OUT")),
        }
        return s

    def cost(self, model: str, tokens_in: int, tokens_out: int) -> float:
        p_in, p_out = self.prices.get(model, (0.0, 0.0))
        return (tokens_in * p_in + tokens_out * p_out) / 1_000_000
