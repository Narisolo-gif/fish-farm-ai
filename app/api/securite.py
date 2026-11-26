"""Vérification de l'appelant de la route d'analyse : seul Django y a droit.

Principe du secret partagé : Django et le service IA connaissent la même longue chaîne
aléatoire (AI_SERVICE_TOKEN, dans les deux .env, jamais dans git). Django l'envoie dans
l'en-tête « X-Service-Token » ; on la compare à la nôtre.

C'est Django qui vérifie les droits de l'UTILISATEUR (manuel) ; ici, on vérifie seulement
que l'appel vient bien de DJANGO. Sans ce contrôle, n'importe qui pourrait consommer le
LLM ou contourner les droits de la plateforme.
"""

import logging
import secrets
from typing import Optional

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import settings

journal = logging.getLogger(__name__)

# APIKeyHeader : FastAPI lit l'en-tête et ajoute un bouton « Authorize » dans /docs pour
# tester à la main. auto_error=False : on renvoie nos propres erreurs, au format habituel.
EN_TETE = APIKeyHeader(name="X-Service-Token", auto_error=False)


def verifier_appelant(jeton: Optional[str] = Security(EN_TETE)) -> None:
    attendu = settings.ai_service_token.get_secret_value()
    if not attendu:
        # Oubli de configuration : on REFUSE tout, on n'ouvre surtout pas la route.
        journal.warning("AI_SERVICE_TOKEN absent : la route d'analyse refuse tous les appels.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "SERVICE_NON_CONFIGURE",
                "message": "L'analyse IA n'est pas disponible pour le moment.",
            },
        )
    # compare_digest : durée identique que les caractères soient justes ou non. Une
    # comparaison « == » s'arrête au premier caractère faux, ce qui permettrait de
    # deviner le secret caractère par caractère en mesurant le temps de réponse.
    if jeton is None or not secrets.compare_digest(jeton.encode(), attendu.encode()):
        journal.warning("Appel refusé : en-tête X-Service-Token absent ou invalide.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "APPELANT_NON_AUTORISE", "message": "Appel non autorisé."},
        )
