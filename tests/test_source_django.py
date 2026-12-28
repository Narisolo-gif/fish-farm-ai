"""Tests du client HTTP Django (tâche 3.2), sans réseau.

Notion : `httpx.MockTransport` remplace le réseau par une fonction Python. Le client
croit parler à Django ; c'est notre « faux Django » (FauxDjango ci-dessous) qui répond.
On peut ainsi tester les cas difficiles à provoquer en vrai : jeton expiré, refresh
révoqué, délai dépassé, Django éteint, réponse non conforme…
"""

import json
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from app.schemas import ContexteLot
from app.services.source_django import ROUTE_LOGIN, ROUTE_REFRESH, SourceDjango
from app.services.source_donnees import LotIntrouvable, SourceDonnees, SourceIndisponible

MOT_DE_PASSE = "mot-de-passe-de-test"
CONTRAT = json.loads(
    (Path(__file__).parent / "donnees" / "contexte_ia.exemple.json").read_text(encoding="utf-8")
)
ROUTE_LOT_1 = "/api/v1/grossissement/lots-grossissement/1/contexte-ia/"


class FauxDjango:
    """Imite les 3 routes utilisées. Les jetons sont numérotés pour suivre la rotation."""

    def __init__(self):
        self.appels = []  # (méthode, chemin) de chaque requête reçue
        self.numero = 0
        self.acces_valides = set()
        self.refresh_valides = set()
        self.identifiants_acceptes = True
        self.reponse_contexte = None  # pour forcer une réponse (erreur, JSON invalide…)

    def _nouveaux_jetons(self):
        self.numero += 1
        acces, refresh = f"acces-{self.numero}", f"refresh-{self.numero}"
        self.acces_valides.add(acces)
        self.refresh_valides.add(refresh)
        return httpx.Response(200, json={"access": acces, "refresh": refresh})

    def expirer_acces(self):
        self.acces_valides.clear()

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        chemin = requete.url.path
        self.appels.append((requete.method, chemin))
        if chemin == ROUTE_LOGIN:
            corps = json.loads(requete.content)
            if self.identifiants_acceptes and corps == {
                "username": "service-ia", "password": MOT_DE_PASSE,
            }:
                return self._nouveaux_jetons()
            return httpx.Response(401, json={"detail": "Identifiants invalides."})
        if chemin == ROUTE_REFRESH:
            refresh = json.loads(requete.content)["refresh"]
            if refresh not in self.refresh_valides:
                return httpx.Response(401, json={"detail": "Jeton invalide."})
            self.refresh_valides.discard(refresh)  # rotation : l'ancien part en liste noire
            return self._nouveaux_jetons()
        # Route contexte-ia
        jeton = requete.headers.get("Authorization", "").removeprefix("Bearer ")
        if jeton not in self.acces_valides:
            return httpx.Response(401, json={"detail": "Jeton expiré."})
        if self.reponse_contexte is not None:
            return self.reponse_contexte
        if chemin == ROUTE_LOT_1:
            return httpx.Response(200, json=CONTRAT)
        return httpx.Response(404, json={"detail": "Pas trouvé."})

    def nombre(self, chemin):
        return sum(1 for _, c in self.appels if c == chemin)


@pytest.fixture
def django():
    return FauxDjango()


def source(transport, mot_de_passe=MOT_DE_PASSE):
    return SourceDjango(
        url_base="http://django.test",
        identifiant="service-ia",
        mot_de_passe=SecretStr(mot_de_passe),
        transport=transport,
    )


def source_vers(django):
    return source(httpx.MockTransport(django))


# --- Parcours normal --------------------------------------------------------------


def test_respecte_le_contrat_commun(django):
    assert isinstance(source_vers(django), SourceDonnees)


def test_connexion_puis_lecture_du_contexte(django):
    contexte = source_vers(django).recuperer_contexte(1)

    assert isinstance(contexte, ContexteLot)
    assert contexte.lot.code == "GR-2026-0001"
    assert django.appels == [("POST", ROUTE_LOGIN), ("GET", ROUTE_LOT_1)]


def test_le_jeton_est_reutilise_d_une_requete_a_l_autre(django):
    client = source_vers(django)
    client.recuperer_contexte(1)
    client.recuperer_contexte(1)

    assert django.nombre(ROUTE_LOGIN) == 1  # un seul login pour deux lectures


def test_lot_inconnu(django):
    with pytest.raises(LotIntrouvable):
        source_vers(django).recuperer_contexte(999)


# --- Renouvellement du jeton --------------------------------------------------------


def test_jeton_expire_renouvele_par_refresh_puis_requete_rejouee(django):
    client = source_vers(django)
    client.recuperer_contexte(1)
    django.expirer_acces()  # 30 minutes plus tard…

    assert client.recuperer_contexte(1).lot.code == "GR-2026-0001"
    assert django.nombre(ROUTE_REFRESH) == 1
    assert django.nombre(ROUTE_LOGIN) == 1  # pas besoin de se reconnecter


def test_rotation_le_nouveau_refresh_est_utilise_la_fois_suivante(django):
    client = source_vers(django)
    client.recuperer_contexte(1)
    django.expirer_acces()
    client.recuperer_contexte(1)  # refresh-1 utilisé, puis mis en liste noire
    django.expirer_acces()

    client.recuperer_contexte(1)  # doit utiliser refresh-2, sinon il faudrait un login

    assert django.nombre(ROUTE_REFRESH) == 2
    assert django.nombre(ROUTE_LOGIN) == 1


def test_refresh_refuse_alors_nouvelle_connexion(django):
    client = source_vers(django)
    client.recuperer_contexte(1)
    django.expirer_acces()
    django.refresh_valides.clear()  # refresh expiré ou révoqué (rotation du mot de passe)

    assert client.recuperer_contexte(1).lot.code == "GR-2026-0001"
    assert django.nombre(ROUTE_LOGIN) == 2


# --- Erreurs : toujours SourceIndisponible, jamais de secret dans le message -------------


def test_identifiants_refuses(django):
    django.identifiants_acceptes = False

    with pytest.raises(SourceIndisponible, match="Identifiants") as erreur:
        source_vers(django).recuperer_contexte(1)
    assert MOT_DE_PASSE not in str(erreur.value)


@pytest.mark.parametrize(
    ("reponse", "attendu"),
    [
        (httpx.Response(403, json={"detail": "Interdit."}), "403"),  # rôle mal configuré
        (httpx.Response(500, text="Erreur serveur"), "500"),
        (httpx.Response(200, text="<html>pas du JSON</html>"), "non conforme"),
        (httpx.Response(200, json={"lot": {"id": 1}}), "non conforme"),  # contrat incomplet
    ],
)
def test_reponse_inattendue_de_django(django, reponse, attendu):
    django.reponse_contexte = reponse

    with pytest.raises(SourceIndisponible, match=attendu):
        source_vers(django).recuperer_contexte(1)


@pytest.mark.parametrize(
    ("exception", "attendu"),
    [
        (httpx.ReadTimeout("trop lent"), "délai dépassé"),
        (httpx.ConnectError("connexion refusée"), "injoignable"),
    ],
)
def test_django_lent_ou_eteint(exception, attendu):
    def panne(requete):
        raise exception

    with pytest.raises(SourceIndisponible, match=attendu):
        source(httpx.MockTransport(panne)).recuperer_contexte(1)


@pytest.mark.parametrize(("identifiant", "mot_de_passe"), [("service-ia", ""), ("", "x")])
def test_identifiants_absents_refuses_des_la_creation(identifiant, mot_de_passe):
    with pytest.raises(ValueError, match="DJANGO_SERVICE_USERNAME"):
        SourceDjango(
            url_base="http://django.test",
            identifiant=identifiant,
            mot_de_passe=SecretStr(mot_de_passe),
        )
