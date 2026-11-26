"""Construction du contexte envoyé au LLM (le message « human »).

Principe : on choisit ce que le LLM voit. Seuls les éléments utiles à l'explication
de l'alerte sont transmis, sous forme de JSON lisible ; rien n'est recalculé.
Tout vient de la route Django `contexte-ia`, qui ne renvoie déjà que des agrégats.
"""

import json

from app.schemas import Alerte, ContexteLot


def construire_contexte(donnees: ContexteLot, alerte: Alerte) -> str:
    # mode="json" : dates converties en texte ISO ("2026-10-31").
    contexte = {
        # Code, niveau, message, seuil (valeur, unité, statut, source) et valeurs.
        "alerte_a_expliquer": alerte.model_dump(mode="json"),
        # Les autres alertes aident à formuler des hypothèses (ex. mortalité + oxygène bas).
        "autres_alertes_du_lot": [
            {"code": autre.code, "niveau": autre.niveau, "message": autre.message}
            for autre in donnees.alertes
            if autre.code != alerte.code
        ],
        # L'identifiant technique ne sert pas au LLM : le code du lot suffit.
        "lot": donnees.lot.model_dump(mode="json", exclude={"id"}),
        "dernieres_valeurs": (
            donnees.dernieres_valeurs.model_dump(mode="json")
            if donnees.dernieres_valeurs
            else None
        ),
        "seuil_poids_vente": donnees.seuil.model_dump(mode="json"),
        "prochaine_pesee": (
            donnees.calendrier.prochaine_pesee.model_dump(mode="json")
            if donnees.calendrier.prochaine_pesee
            else None
        ),
        # Agrégats de la fenêtre (bassin, eau, alimentation, mortalité, croissance).
        "contexte_elevage": donnees.contexte_elevage.model_dump(mode="json"),
    }
    # ensure_ascii=False garde les accents lisibles ; indent aide le modèle à lire.
    return json.dumps(contexte, ensure_ascii=False, indent=2)
