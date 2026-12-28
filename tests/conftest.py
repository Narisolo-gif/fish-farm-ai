"""Réglages communs à tous les tests (pytest lit ce fichier automatiquement).

Les tests ne doivent JAMAIS dépendre du .env du développeur : même si .env contient
SOURCE_DONNEES=django, les tests utilisent la source simulée et ne contactent pas Django.
Seuls les tests « réels » (variables TEST_..._REEL) font exception, explicitement.
"""

import pytest
from pydantic import SecretStr

from app.api.dependances import _source_partagee
from app.core.config import settings

# Secret partagé utilisé par les tests à la place de celui du .env.
JETON_TEST = "jeton-de-test-django"


@pytest.fixture(autouse=True)
def source_simulee_par_defaut(monkeypatch):
    monkeypatch.setattr(settings, "source_donnees", "simulee")
    _source_partagee.cache_clear()
    yield
    _source_partagee.cache_clear()


@pytest.fixture(autouse=True)
def secret_partage_de_test(monkeypatch):
    monkeypatch.setattr(settings, "ai_service_token", SecretStr(JETON_TEST))
