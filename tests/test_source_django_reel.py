"""Test RÉEL de la connexion au backend Django (désactivé par défaut).

Prérequis : backend démarré, compte de service créé
(`docker exec -it fish_farm_backend python manage.py creer_compte_service_ia`),
DJANGO_SERVICE_USERNAME / DJANGO_SERVICE_PASSWORD dans .env.

    docker compose run --rm -e TEST_DJANGO_REEL=1 -e TEST_DJANGO_LOT_ID=1 ai-service \
        python -m pytest tests/test_source_django_reel.py -v -s

Ce test N'APPELLE PAS le LLM : les données réelles de la ferme ne partent pas vers
Gemini (règle du manuel). Il n'affiche que des codes, jamais de secret.
"""

import os

import pytest

from app.core.config import settings
from app.schemas import ContexteLot
from app.services.source_django import SourceDjango
from app.services.source_donnees import LotIntrouvable

pytestmark = pytest.mark.skipif(
    os.environ.get("TEST_DJANGO_REEL") != "1",
    reason="Test réel désactivé (définir TEST_DJANGO_REEL=1).",
)


def source_reelle():
    return SourceDjango(
        url_base=settings.django_api_url,
        identifiant=settings.django_service_username,
        mot_de_passe=settings.django_service_password,
        delai_s=settings.django_timeout_s,
    )


def test_lecture_du_contexte_d_un_lot_reel():
    lot_id = int(os.environ.get("TEST_DJANGO_LOT_ID", "1"))

    contexte = source_reelle().recuperer_contexte(lot_id)

    assert isinstance(contexte, ContexteLot)
    print(f"\nLot {contexte.lot.code} : alertes {[a.code for a in contexte.alertes]}")


def test_lot_inexistant_reel():
    with pytest.raises(LotIntrouvable):
        source_reelle().recuperer_contexte(999_999)
