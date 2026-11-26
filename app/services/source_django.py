"""Source de données réelle : client HTTP de l'API Django (route `contexte-ia`).

Remplace SourceSimulee sans changer le workflow : même contrat SourceDonnees.

Authentification (SimpleJWT, compte de service « Service IA », lecture seule) :
1. POST /api/auth/login/   {username, password} -> {access, refresh}
2. GET  .../contexte-ia/   avec l'en-tête « Authorization: Bearer <access> »
3. Le jeton d'accès expire vite (30 min) : sur une réponse 401, on le renouvelle par
   POST /api/auth/refresh/ {refresh} -> {access, refresh}. Django fait tourner le refresh
   (ROTATE_REFRESH_TOKENS) : on garde le NOUVEAU, l'ancien est mis en liste noire.
   Si le refresh est refusé (expiré, révoqué), on refait un login.

Le service IA ne fait que LIRE : aucune autre route Django n'est appelée.
"""

import logging
import threading
from typing import Optional

import httpx
from pydantic import SecretStr

from app.schemas import ContexteLot
from app.services.source_donnees import LotIntrouvable, SourceDonnees, SourceIndisponible

journal = logging.getLogger(__name__)

ROUTE_LOGIN = "/api/auth/login/"
ROUTE_REFRESH = "/api/auth/refresh/"
ROUTE_CONTEXTE = "/api/v1/grossissement/lots-grossissement/{lot_id}/contexte-ia/"


class SourceDjango(SourceDonnees):
    def __init__(
        self,
        url_base: str,
        identifiant: str,
        mot_de_passe: SecretStr,
        delai_s: float = 10.0,
        transport: Optional[httpx.BaseTransport] = None,  # remplacé dans les tests
    ):
        if not identifiant or not mot_de_passe.get_secret_value():
            raise ValueError(
                "DJANGO_SERVICE_USERNAME et DJANGO_SERVICE_PASSWORD doivent être définis dans .env."
            )
        self._identifiant = identifiant
        self._mot_de_passe = mot_de_passe  # reste un SecretStr : jamais affiché
        # Un seul client HTTP, réutilisé : il garde les connexions ouvertes (plus rapide).
        # timeout : au-delà, on abandonne au lieu de bloquer l'utilisateur.
        self._http = httpx.Client(
            base_url=url_base,
            timeout=delai_s,
            transport=transport,
            headers={"Accept": "application/json"},
        )
        # Les requêtes FastAPI arrivent dans plusieurs threads : le verrou évite que deux
        # requêtes renouvellent le jeton en même temps (avec la rotation, la seconde
        # utiliserait un refresh déjà mis en liste noire).
        self._verrou = threading.Lock()
        self._acces: Optional[str] = None
        self._refresh: Optional[str] = None

    # --- Contrat SourceDonnees -----------------------------------------------------

    def recuperer_contexte(self, lot_id: int) -> ContexteLot:
        reponse = self._get_authentifie(ROUTE_CONTEXTE.format(lot_id=lot_id))
        if reponse.status_code == 404:
            raise LotIntrouvable(lot_id)
        if reponse.status_code == 403:
            raise SourceIndisponible(
                "Django refuse l'accès au contexte-ia (403) : vérifier le rôle du compte de service."
            )
        if reponse.status_code != 200:
            raise SourceIndisponible(f"Django a répondu {reponse.status_code} sur contexte-ia.")
        try:
            # Même validation que pour les données simulées : on ne fait confiance à
            # aucune donnée reçue sans contrôle.
            return ContexteLot.model_validate(reponse.json())
        except ValueError as exc:  # JSON illisible ou contrat non respecté
            raise SourceIndisponible("Réponse de Django non conforme au contrat contexte-ia.") from exc

    # --- Authentification ----------------------------------------------------------

    def _get_authentifie(self, chemin: str) -> httpx.Response:
        acces = self._jeton_acces()
        reponse = self._envoyer("GET", chemin, jeton=acces)
        if reponse.status_code == 401:  # jeton expiré : on le renouvelle, une seule fois
            acces = self._renouveler(acces)
            reponse = self._envoyer("GET", chemin, jeton=acces)
        return reponse

    def _jeton_acces(self) -> str:
        with self._verrou:
            if self._acces is None:
                self._connexion()
            return self._acces

    def _renouveler(self, jeton_perime: str) -> str:
        with self._verrou:
            if self._acces != jeton_perime:
                return self._acces  # un autre thread l'a déjà renouvelé
            if self._refresh is not None:
                reponse = self._envoyer("POST", ROUTE_REFRESH, json={"refresh": self._refresh})
                if reponse.status_code == 200:
                    self._enregistrer_jetons(reponse)
                    return self._acces
                journal.info("Refresh refusé par Django (%s) : nouvelle connexion.", reponse.status_code)
            self._connexion()
            return self._acces

    def _connexion(self) -> None:
        reponse = self._envoyer(
            "POST",
            ROUTE_LOGIN,
            json={
                "username": self._identifiant,
                "password": self._mot_de_passe.get_secret_value(),
            },
        )
        if reponse.status_code == 401:
            raise SourceIndisponible(
                "Identifiants du compte de service refusés par Django "
                "(compte absent, désactivé ou mot de passe changé)."
            )
        if reponse.status_code != 200:
            raise SourceIndisponible(f"Connexion à Django impossible ({reponse.status_code}).")
        self._enregistrer_jetons(reponse)

    def _enregistrer_jetons(self, reponse: httpx.Response) -> None:
        try:
            donnees = reponse.json()
            self._acces = donnees["access"]
        except (ValueError, KeyError, TypeError) as exc:
            raise SourceIndisponible("Réponse d'authentification de Django illisible.") from exc
        # Rotation : Django renvoie un nouveau refresh ; sinon on garde l'actuel.
        self._refresh = donnees.get("refresh", self._refresh)

    # --- Transport -----------------------------------------------------------------

    def _envoyer(self, methode: str, chemin: str, jeton: Optional[str] = None, **options) -> httpx.Response:
        entetes = {"Authorization": f"Bearer {jeton}"} if jeton else {}
        try:
            return self._http.request(methode, chemin, headers=entetes, **options)
        except httpx.TimeoutException as exc:
            raise SourceIndisponible(f"Django ne répond pas (délai dépassé sur {chemin}).") from exc
        except httpx.HTTPError as exc:  # connexion refusée, nom d'hôte inconnu…
            raise SourceIndisponible(f"Django injoignable ({type(exc).__name__}).") from exc
