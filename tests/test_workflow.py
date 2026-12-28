"""Tests du workflow LangGraph (tâche 1.4).

On assemble les vraies pièces (source simulée, workflow) avec le FAUX client LLM :
on teste notre orchestration, pas la qualité d'un modèle.
"""

import json
import re

import pytest

from app.ai.client_llm import ErreurLLM
from app.ai.faux_client import FauxClientLLM
from app.mock_data import CONTEXTES_SIMULES
from app.schemas import AnalyseRequest, AnalyseResponse, ContexteLot, ReponseLLM
from app.services.source_donnees import LotIntrouvable, SourceDonnees
from app.services.source_simulee import SourceSimulee
from app.workflows.analyse_alerte import AlerteIntrouvable, analyser_alerte
from app.workflows.consignes import CONSIGNES_PAR_ALERTE, CONSIGNE_PAR_DEFAUT

REPONSE = ReponseLLM(
    constat="La pesée prévue le 2026-10-27 n'a pas été saisie.",
    explication="Le suivi de la croissance pourrait être faussé.",
    action_proposee="Réaliser une pesée sur échantillon cette semaine.",
)


def lancer(lot_id, code_alerte, client=None, source=None):
    client = client or FauxClientLLM(REPONSE)
    resultat = analyser_alerte(
        AnalyseRequest(lot_id=lot_id, code_alerte=code_alerte),
        source=source or SourceSimulee(),
        client=client,
    )
    return resultat, client


def contexte_envoye(client):
    """Le contexte est envoyé au LLM sous forme de JSON : on le relit."""
    return json.loads(client.appels[0]["contexte"])


# --- Parcours normal --------------------------------------------------------------


def test_le_workflow_renvoie_l_analyse_du_llm():
    resultat, client = lancer(2, "PESEE_EN_RETARD")

    assert isinstance(resultat, AnalyseResponse)
    assert resultat.lot_id == 2
    assert resultat.code_alerte == "PESEE_EN_RETARD"
    assert resultat.analyse == REPONSE
    assert len(client.appels) == 1  # un seul appel au LLM


def test_les_consignes_contiennent_les_regles_generales_et_celles_de_l_alerte():
    _, client = lancer(2, "PESEE_EN_RETARD")
    consignes = client.appels[0]["consignes"]

    assert "N'invente aucune valeur" in consignes
    assert CONSIGNES_PAR_ALERTE["PESEE_EN_RETARD"] in consignes


def test_le_contexte_contient_l_alerte_a_expliquer_et_ses_valeurs():
    _, client = lancer(2, "PESEE_EN_RETARD")
    alerte = contexte_envoye(client)["alerte_a_expliquer"]

    assert alerte["code"] == "PESEE_EN_RETARD"
    assert alerte["message"] == "La pesée prévue le 2026-10-27 n'a pas été saisie."
    assert alerte["valeurs"]["jours_de_retard"] == 4
    # Le seuil franchi, son statut et sa source viennent de Django.
    assert alerte["seuil"]["unite"] == "jour"
    assert alerte["seuil"]["statut"] == "PROVISOIRE"


def test_le_contexte_cite_les_autres_alertes_du_lot_avec_leur_niveau():
    _, client = lancer(6, "OXYGENE_BAS")
    autres = contexte_envoye(client)["autres_alertes_du_lot"]

    assert {(a["code"], a["niveau"]) for a in autres} == {
        ("MORTALITE_ELEVEE", "critique"),
        ("TEMPERATURE_ELEVEE", "attention"),
    }


def test_le_contexte_transmet_le_contexte_d_elevage():
    _, client = lancer(7, "AMMONIAC_TOXIQUE")
    contexte = contexte_envoye(client)

    elevage = contexte["contexte_elevage"]
    assert elevage["fenetre_jours"] == 7
    assert elevage["alimentation"]["bassin_mixte"] is True
    assert elevage["eau"]["derniere_mesure"]["ammoniac_toxique_estime_mg_l"] == 0.3448
    assert contexte["prochaine_pesee"]["date_prevue"] == "2026-10-31"


def test_le_contexte_ne_contient_pas_l_identifiant_technique_du_lot():
    _, client = lancer(6, "OXYGENE_BAS")

    assert "id" not in contexte_envoye(client)["lot"]


def test_donnees_manquantes_transmises_comme_null():
    _, client = lancer(9, "PESEE_EN_RETARD")
    contexte = contexte_envoye(client)

    # null = « donnée non disponible » : les consignes demandent de le signaler.
    assert contexte["dernieres_valeurs"] is None
    assert contexte["contexte_elevage"]["eau"]["derniere_mesure"] is None
    assert contexte["contexte_elevage"]["mortalite_pertes"]["morts"]["total"] is None


# --- Consignes métier ------------------------------------------------------------

# Codes du catalogue Django (fish_farm-backend/apps/grossissement/alertes.py).
CODES_DJANGO = {
    "PESEE_EN_RETARD", "POIDS_VENTE_ATTEINT", "OXYGENE_BAS", "TEMPERATURE_ELEVEE",
    "TEMPERATURE_BASSE", "AMMONIAC_ELEVE", "AMMONIAC_TOXIQUE", "NITRITE_ELEVE",
    "NITRATE_ELEVE", "MORTALITE_ELEVEE",
}


def test_chaque_code_django_a_ses_propres_consignes():
    assert set(CONSIGNES_PAR_ALERTE) == CODES_DJANGO


def test_les_consignes_ne_contiennent_aucun_seuil_chiffre():
    # Les seuils viennent de Django, dans l'alerte : le prompt n'en invente pas.
    # \b\d : un nombre isolé (« 3 mg/L »), pas un chiffre dans un mot (« NH3 »).
    for code, consigne in CONSIGNES_PAR_ALERTE.items():
        assert not re.search(r"\b\d", consigne), code


def test_les_consignes_demandent_de_signaler_un_seuil_provisoire_et_l_urgence():
    _, client = lancer(6, "MORTALITE_ELEVEE")
    consignes = client.appels[0]["consignes"]

    assert "PROVISOIRE" in consignes
    assert "« critique » = situation urgente" in consignes


class SourceAvecAlerteNouvelle(SourceDonnees):
    """Simule une alerte que Django ajouterait plus tard, encore sans consignes."""

    def recuperer_contexte(self, lot_id):
        donnees = json.loads(json.dumps(CONTEXTES_SIMULES[1]))
        donnees["alertes"] = [{
            "code": "NOUVELLE_ALERTE",
            "niveau": "info",
            "message": "Test.",
            "seuil": {"valeur": 1, "unite": "u", "statut": "PROVISOIRE", "source": "Test"},
            "valeurs": {},
        }]
        return ContexteLot.model_validate(donnees)


def test_une_alerte_sans_consignes_utilise_la_consigne_par_defaut():
    _, client = lancer(1, "NOUVELLE_ALERTE", source=SourceAvecAlerteNouvelle())

    assert CONSIGNE_PAR_DEFAUT in client.appels[0]["consignes"]


# --- Erreurs : le LLM n'est jamais appelé pour rien --------------------------------


def test_lot_inconnu():
    client = FauxClientLLM(REPONSE)

    with pytest.raises(LotIntrouvable):
        lancer(999, "PESEE_EN_RETARD", client=client)
    assert client.appels == []


def test_alerte_absente_du_lot_est_refusee():
    # LOT001 n'a aucune alerte : on ne demande pas au LLM d'expliquer une alerte inventée.
    client = FauxClientLLM(REPONSE)

    with pytest.raises(AlerteIntrouvable, match="MORTALITE_ELEVEE"):
        lancer(1, "MORTALITE_ELEVEE", client=client)
    assert client.appels == []


def test_une_panne_du_llm_remonte_en_erreur_llm():
    client = FauxClientLLM(erreur=ErreurLLM("Le modèle de langage est indisponible."))

    with pytest.raises(ErreurLLM):
        lancer(2, "PESEE_EN_RETARD", client=client)


def test_une_reponse_vide_du_llm_est_refusee_a_la_validation():
    client = FauxClientLLM(reponse=None)

    with pytest.raises(ErreurLLM, match="invalide"):
        lancer(2, "PESEE_EN_RETARD", client=client)
