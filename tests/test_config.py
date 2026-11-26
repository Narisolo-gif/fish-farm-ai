"""Tests de la configuration (app/core/config.py) liés à la source Django (tâche 3.2)."""

import pytest
from pydantic import ValidationError

from app.api.dependances import creer_source
from app.core.config import Settings, settings
from app.services.source_django import SourceDjango
from app.services.source_simulee import SourceSimulee


def test_le_mot_de_passe_django_est_masque_a_l_affichage():
    config = Settings(_env_file=None, django_service_password="secret-tres-prive")

    assert "secret-tres-prive" not in repr(config)
    assert "secret-tres-prive" not in str(config.django_service_password)
    assert config.django_service_password.get_secret_value() == "secret-tres-prive"


def test_source_simulee_par_defaut():
    assert Settings(_env_file=None).source_donnees == "simulee"


def test_source_inconnue_refusee():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, source_donnees="fichier")


def test_gemini_refuse_en_production():
    # Règle du manuel : Gemini (offre gratuite) ne reçoit que des données de test.
    with pytest.raises(ValidationError, match="données de test"):
        Settings(_env_file=None, app_env="production", llm_model="google_genai:gemini-2.5-flash")


def test_modele_de_production_accepte_en_production():
    config = Settings(_env_file=None, app_env="production", llm_model="openai:gpt-6.2-sol")

    assert config.llm_model == "openai:gpt-6.2-sol"


def test_creer_source_suit_la_configuration(monkeypatch):
    assert isinstance(creer_source(), SourceSimulee)

    monkeypatch.setattr(settings, "source_donnees", "django")
    monkeypatch.setattr(settings, "django_service_username", "service-ia")
    monkeypatch.setattr(settings, "django_service_password", Settings(
        _env_file=None, django_service_password="x"
    ).django_service_password)

    assert isinstance(creer_source(), SourceDjango)
