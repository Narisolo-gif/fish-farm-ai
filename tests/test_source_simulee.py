"""Tests de la source de données simulée.

La source simulée remplace provisoirement l'API Django : elle renvoie le contexte d'un
lot AU FORMAT DE LA ROUTE `contexte-ia`, avec les alertes déjà présentes. Le service
IA les lit sans rien recalculer.
"""

import pytest

from app.mock_data import CONTEXTES_SIMULES
from app.schemas import ContexteLot
from app.services.source_donnees import LotIntrouvable, SourceDonnees
from app.services.source_simulee import SourceSimulee

# Codes du catalogue Django (fish_farm-backend/apps/grossissement/alertes.py).
CODES_DJANGO = {
    "PESEE_EN_RETARD", "POIDS_VENTE_ATTEINT", "OXYGENE_BAS", "TEMPERATURE_ELEVEE",
    "TEMPERATURE_BASSE", "AMMONIAC_ELEVE", "AMMONIAC_TOXIQUE", "NITRITE_ELEVE",
    "NITRATE_ELEVE", "MORTALITE_ELEVEE",
}
GRAVITE = {"info": 0, "attention": 1, "critique": 2}


def codes_alertes(contexte):
    return {alerte.code for alerte in contexte.alertes}


def tous_les_contextes():
    return [SourceSimulee().recuperer_contexte(lot_id) for lot_id in sorted(CONTEXTES_SIMULES)]


def test_source_simulee_respecte_le_contrat_commun():
    # Le workflow ne connaît que SourceDonnees : demain, le client Django
    # prendra la place de SourceSimulee sans rien changer d'autre.
    assert isinstance(SourceSimulee(), SourceDonnees)


@pytest.mark.parametrize("lot_id", sorted(CONTEXTES_SIMULES))
def test_chaque_scenario_est_au_format_django(lot_id):
    contexte = SourceSimulee().recuperer_contexte(lot_id)

    assert isinstance(contexte, ContexteLot)
    assert contexte.lot.id == lot_id


def test_lot_inconnu_leve_une_erreur_claire():
    with pytest.raises(LotIntrouvable, match="999"):
        SourceSimulee().recuperer_contexte(999)


@pytest.mark.parametrize(
    ("lot_id", "alertes_attendues"),
    [
        (1, set()),  # situation normale
        (2, {"PESEE_EN_RETARD"}),
        (3, {"POIDS_VENTE_ATTEINT"}),
        (6, {"MORTALITE_ELEVEE", "OXYGENE_BAS", "TEMPERATURE_ELEVEE"}),
        (7, {"AMMONIAC_ELEVE", "AMMONIAC_TOXIQUE", "NITRITE_ELEVE"}),
        (9, {"PESEE_EN_RETARD"}),  # données incomplètes
    ],
)
def test_scenarios_et_leurs_alertes(lot_id, alertes_attendues):
    contexte = SourceSimulee().recuperer_contexte(lot_id)

    assert codes_alertes(contexte) == alertes_attendues


def test_les_alertes_simulees_n_utilisent_que_des_codes_django():
    codes = set().union(*(codes_alertes(c) for c in tous_les_contextes()))

    assert codes <= CODES_DJANGO


def test_alertes_triees_de_la_plus_grave_a_la_moins_grave_comme_django():
    for contexte in tous_les_contextes():
        gravites = [GRAVITE[alerte.niveau] for alerte in contexte.alertes]
        assert gravites == sorted(gravites, reverse=True), contexte.lot.code


def test_seuils_provisoires_tant_que_l_exploitation_n_a_pas_valide():
    for contexte in tous_les_contextes():
        for alerte in contexte.alertes:
            assert alerte.seuil.statut == "PROVISOIRE"
            assert alerte.seuil.source  # une source est toujours citée


def test_alertes_coherentes_avec_les_agregats():
    # Une alerte d'eau repose sur une valeur réellement présente dans le contexte.
    lot6 = SourceSimulee().recuperer_contexte(6)
    oxygene = next(a for a in lot6.alertes if a.code == "OXYGENE_BAS")
    eau = lot6.contexte_elevage.eau
    assert oxygene.valeurs["valeur_mg_l"] == eau.oxygene_aube_min.valeur_mg_l
    assert oxygene.valeurs["valeur_mg_l"] < oxygene.seuil.valeur

    lot7 = SourceSimulee().recuperer_contexte(7)
    toxique = next(a for a in lot7.alertes if a.code == "AMMONIAC_TOXIQUE")
    derniere = lot7.contexte_elevage.eau.derniere_mesure
    assert toxique.valeurs["valeur_mg_l"] == derniere.ammoniac_toxique_estime_mg_l
    assert toxique.valeurs["ph"] == derniere.ph


def test_lot_aux_donnees_incompletes():
    contexte = SourceSimulee().recuperer_contexte(9)
    elevage = contexte.contexte_elevage

    assert contexte.dernieres_valeurs is None
    assert elevage.eau.nombre_mesures == 0
    assert elevage.eau.derniere_mesure is None
    # Aucune saisie : total inconnu (None), jamais « zéro mort ».
    assert elevage.mortalite_pertes.morts.total is None
    assert elevage.tendance_croissance.points == []


def test_modifier_un_resultat_ne_modifie_pas_les_donnees_simulees():
    source = SourceSimulee()
    premier = source.recuperer_contexte(6)
    premier.alertes.clear()

    assert len(source.recuperer_contexte(6).alertes) == 3
