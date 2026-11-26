"""Contrat commun à toutes les sources de données du service IA.

Le workflow ne dépend QUE de ce contrat, jamais d'une source précise :
- aujourd'hui : SourceSimulee (données simulées, app/services/source_simulee.py) ;
- étape 3     : un client HTTP vers la route Django `contexte-ia`.
Changer de source ne demandera donc aucune modification du workflow.
"""

from abc import ABC, abstractmethod

from app.schemas import ContexteLot


class LotIntrouvable(Exception):
    """Le lot demandé n'existe pas dans la source de données."""

    def __init__(self, lot_id: int):
        self.lot_id = lot_id
        super().__init__(f"Lot introuvable : {lot_id}")


class SourceIndisponible(Exception):
    """La source ne peut pas fournir les données pour le moment (Django injoignable, trop
    lent, compte refusé, réponse non conforme…). La route renvoie alors une erreur propre :
    la plateforme continue de fonctionner sans l'IA. Le message est destiné aux journaux,
    jamais à l'utilisateur, et ne contient aucun secret."""


class SourceDonnees(ABC):
    """Interface : toute source DOIT fournir le contexte d'un lot au format Django.

    ABC (Abstract Base Class) : on ne peut pas instancier SourceDonnees directement,
    et une sous-classe qui oublie `recuperer_contexte` provoque une erreur dès sa création.
    """

    @abstractmethod
    def recuperer_contexte(self, lot_id: int) -> ContexteLot:
        """Renvoie le contexte validé du lot (route `contexte-ia`).

        Lève LotIntrouvable si le lot n'existe pas, SourceIndisponible si la source ne
        peut pas répondre.
        """
