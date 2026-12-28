"""Tests du secret partagé Django -> service IA (tâche 3.4, partie service IA).

Seul Django connaît AI_SERVICE_TOKEN : sans le bon en-tête X-Service-Token, la route
d'analyse refuse l'appel AVANT d'interroger Django ou le LLM.
"""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.ai.faux_client import FauxClientLLM
from app.api.dependances import obtenir_client_llm, obtenir_source
from app.core.config import settings
from app.main import app
from app.schemas import ReponseLLM
from app.services.source_simulee import SourceSimulee
from tests.conftest import JETON_TEST

URL = "/api/v1/ai/analyze"
REQUETE = {"lot_id": 2, "code_alerte": "PESEE_EN_RETARD"}


@pytest.fixture
def faux_llm():
    client_llm = FauxClientLLM(ReponseLLM(constat="a", explication="b", action_proposee="c"))
    app.dependency_overrides[obtenir_client_llm] = lambda: client_llm
    app.dependency_overrides[obtenir_source] = lambda: SourceSimulee()
    yield client_llm
    app.dependency_overrides.clear()


def appeler(entetes=None, corps=REQUETE):
    return TestClient(app).post(URL, json=corps, headers=entetes or {})


def test_le_bon_secret_est_accepte(faux_llm):
    reponse = appeler({"X-Service-Token": JETON_TEST})

    assert reponse.status_code == 200


@pytest.mark.parametrize(
    "entetes",
    [
        {},  # en-tête absent : un navigateur, un script quelconque
        {"X-Service-Token": "mauvais-secret"},
        {"X-Service-Token": JETON_TEST[:-1]},  # presque bon : toujours refusé
        {"Authorization": f"Bearer {JETON_TEST}"},  # bon secret, mauvais en-tête
    ],
)
def test_appel_sans_le_bon_secret_refuse_sans_appeler_le_llm(faux_llm, entetes):
    reponse = appeler(entetes)

    assert reponse.status_code == 401
    assert reponse.json()["detail"]["code"] == "APPELANT_NON_AUTORISE"
    assert faux_llm.appels == []  # refusé avant tout coût


def test_secret_verifie_avant_la_lecture_du_corps(faux_llm):
    # Un inconnu n'apprend rien du format attendu : 401, pas 422.
    reponse = appeler({}, corps={"n'importe": "quoi"})

    assert reponse.status_code == 401


def test_sans_secret_configure_tout_est_refuse(faux_llm, monkeypatch):
    # Oubli de AI_SERVICE_TOKEN : la route se FERME, elle ne s'ouvre pas à tous.
    monkeypatch.setattr(settings, "ai_service_token", SecretStr(""))

    for entetes in ({}, {"X-Service-Token": ""}, {"X-Service-Token": JETON_TEST}):
        reponse = appeler(entetes)
        assert reponse.status_code == 503
        assert reponse.json()["detail"]["code"] == "SERVICE_NON_CONFIGURE"
    assert faux_llm.appels == []


def test_le_secret_n_apparait_dans_aucune_reponse(faux_llm):
    reponse = appeler({"X-Service-Token": "mauvais-secret"})

    assert JETON_TEST not in reponse.text


def test_health_reste_accessible_sans_secret():
    # Docker (healthcheck) et la supervision appellent /health sans secret.
    assert TestClient(app).get("/health").status_code == 200
