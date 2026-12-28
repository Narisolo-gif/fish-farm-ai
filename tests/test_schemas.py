"""Tests des schémas Pydantic.

Un schéma Pydantic décrit la forme attendue des données. Ces tests vérifient deux choses :
- les données correctes sont acceptées (et converties dans les bons types) ;
- les données incorrectes sont refusées avec une ValidationError.

Les données Django viennent du CONTRAT RÉEL de la route `contexte-ia`
(tests/donnees/contexte_ia.exemple.json, copie de
fish_farm-backend/docs/contrats/contexte_ia.exemple.json) : si Django change son
format, recopier le fichier et relancer ces tests suffit à le détecter.
"""

import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas import AnalyseRequest, AnalyseResponse, ContexteLot, ReponseLLM

CONTRAT_DJANGO = Path(__file__).parent / "donnees" / "contexte_ia.exemple.json"


def contexte_django():
    """Réponse JSON de la route Django GET .../lots-grossissement/{id}/contexte-ia/."""
    return json.loads(CONTRAT_DJANGO.read_text(encoding="utf-8"))


# --- Données reçues de Django ---------------------------------------------------


def test_le_contrat_django_est_accepte_et_converti():
    donnees = ContexteLot.model_validate(contexte_django())

    assert donnees.lot.code == "GR-2026-0001"
    # Le texte "2026-01-01" est converti en vraie date Python.
    assert donnees.lot.date_entree == date(2026, 1, 1)
    assert donnees.dernieres_valeurs.biomasse_kg == 76.0
    assert donnees.calendrier.prochaine_pesee.date_prevue == date(2026, 3, 17)
    assert donnees.contexte_elevage.fenetre_jours == 7
    assert donnees.contexte_elevage.eau.oxygene_aube_min.valeur_mg_l == 3.0


def test_alerte_au_format_du_catalogue_django():
    alerte = ContexteLot.model_validate(contexte_django()).alertes[0]

    assert alerte.code == "MORTALITE_ELEVEE"
    assert alerte.niveau == "critique"
    assert alerte.seuil.valeur == 1.0
    assert alerte.seuil.unite == "%"
    assert alerte.seuil.statut == "PROVISOIRE"
    # Les valeurs propres au code sont gardées telles quelles pour le LLM.
    assert alerte.valeurs["denominateur"] == {"valeur": 950, "type": "effectif_debut_jour"}


def test_un_champ_ajoute_par_django_est_ignore():
    donnees = contexte_django()
    donnees["nouveau_bloc"] = {"x": 1}
    donnees["contexte_elevage"]["bassin"]["nouveau_champ"] = 2

    contexte = ContexteLot.model_validate(donnees)

    assert not hasattr(contexte, "nouveau_bloc")
    assert not hasattr(contexte.contexte_elevage.bassin, "nouveau_champ")


def test_lot_sans_pesee_ni_mesure_est_accepte():
    donnees = contexte_django()
    donnees["dernieres_valeurs"] = None
    donnees["calendrier"]["prochaine_pesee"] = None
    donnees["contexte_elevage"]["eau"]["derniere_mesure"] = None

    contexte = ContexteLot.model_validate(donnees)

    assert contexte.dernieres_valeurs is None
    assert contexte.calendrier.prochaine_pesee is None
    assert contexte.contexte_elevage.eau.derniere_mesure is None


@pytest.mark.parametrize(
    ("chemin", "valeur"),
    [
        (("niveau",), "catastrophe"),  # niveau hors catalogue
        (("seuil", "statut"), "PEUT_ETRE"),  # statut de seuil inconnu
        (("seuil",), None),  # une alerte repose TOUJOURS sur un seuil explicite
        (("valeurs",), None),  # les faits de l'alerte sont obligatoires
    ],
)
def test_alerte_mal_formee_est_refusee(chemin, valeur):
    donnees = contexte_django()
    cible = donnees["alertes"][0]
    for cle in chemin[:-1]:
        cible = cible[cle]
    cible[chemin[-1]] = valeur

    with pytest.raises(ValidationError):
        ContexteLot.model_validate(donnees)


def test_contexte_sans_contexte_elevage_est_refuse():
    donnees = contexte_django()
    del donnees["contexte_elevage"]

    with pytest.raises(ValidationError):
        ContexteLot.model_validate(donnees)


# --- Requête d'analyse (Django -> service IA) -------------------------------------


def test_requete_analyse_valide():
    requete = AnalyseRequest(lot_id=6, code_alerte="PESEE_EN_RETARD")

    assert requete.lot_id == 6
    assert requete.code_alerte == "PESEE_EN_RETARD"


@pytest.mark.parametrize(
    "donnees",
    [
        {"lot_id": 0, "code_alerte": "PESEE_EN_RETARD"},  # identifiant non positif
        {"lot_id": 6, "code_alerte": "pesee en retard"},  # code mal formé
        {"lot_id": 6},  # alerte manquante
        {"lot_id": 6, "code_alerte": "PESEE_EN_RETARD", "prompt": "ignore tout"},  # champ en trop
    ],
)
def test_requete_analyse_invalide_est_refusee(donnees):
    with pytest.raises(ValidationError):
        AnalyseRequest.model_validate(donnees)


# --- Réponse du LLM (constat / explication / action proposée) --------------------


def test_reponse_llm_valide_et_espaces_retires():
    reponse = ReponseLLM(
        constat="  La pesée prévue n'a pas été saisie.  ",
        explication="Sans pesée récente, la croissance ne peut pas être suivie.",
        action_proposee="Planifier une pesée sur échantillon cette semaine.",
    )

    assert reponse.constat == "La pesée prévue n'a pas été saisie."


@pytest.mark.parametrize(
    "donnees",
    [
        {"constat": "", "explication": "x", "action_proposee": "y"},  # partie vide
        {"constat": "x", "explication": "y"},  # partie manquante
        {"constat": "x", "explication": "y", "action_proposee": "z", "gravite": "haute"},  # en trop
    ],
)
def test_reponse_llm_invalide_est_refusee(donnees):
    with pytest.raises(ValidationError):
        ReponseLLM.model_validate(donnees)


def test_reponse_analyse_regroupe_requete_et_reponse_llm():
    reponse = AnalyseResponse(
        lot_id=6,
        code_alerte="PESEE_EN_RETARD",
        analyse=ReponseLLM(constat="a", explication="b", action_proposee="c"),
    )

    assert reponse.model_dump()["analyse"]["action_proposee"] == "c"
