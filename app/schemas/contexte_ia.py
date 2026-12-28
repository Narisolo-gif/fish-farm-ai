"""Contexte d'un lot tel que renvoyé par l'API Django au service IA.

Route source : GET /api/v1/grossissement/lots-grossissement/{id}/contexte-ia/
Contrat : fish_farm-backend/docs/contrats/contexte_ia.exemple.json (copié dans
tests/donnees/ pour vérifier que ces schémas l'acceptent).

Django ne renvoie sur cette route que des AGRÉGATS (règle du manuel) : ni ligne de
mesure, ni texte libre, ni identité. Ces schémas vérifient la forme des données ;
ils ne recalculent jamais rien (Django est la source de vérité).

`extra="ignore"` : un champ ajouté plus tard par Django ne casse pas le service IA,
il est simplement écarté.
"""

from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict


class SchemaDjango(BaseModel):
    """Base commune : les champs envoyés par Django mais non déclarés sont ignorés."""

    model_config = ConfigDict(extra="ignore")


# --- Blocs repris du suivi (même format que la page de suivi) ---------------------


class Lot(SchemaDjango):
    id: int
    code: str
    espece: str
    reference_bassin: str
    statut: str
    date_entree: date  # Django envoie "2026-09-01" ; Pydantic le convertit en date.
    jour_de_cycle: int
    effectif_initial: int
    poids_moyen_initial: Optional[float] = None
    effectif_vivant_actuel: int


class DernieresValeurs(SchemaDjango):
    """Indicateurs calculés par Django lors de la dernière pesée validée."""

    date_pesee: date
    jour_de_cycle: int
    effectif_vivant: Optional[int] = None
    poids_moyen: float
    biomasse_kg: Optional[float] = None
    gmq_periode: Optional[float] = None  # gain moyen quotidien (g/j) depuis la pesée précédente
    gmq_cumule: Optional[float] = None  # gain moyen quotidien depuis la mise en bassin
    ic_periode: Optional[float] = None  # indice de conversion alimentaire (ICA)
    ic_cumule: Optional[float] = None
    provende_periode_kg: Optional[float] = None
    # Comment la valeur a été obtenue, ex. {"biomasse_kg": "estimée"}.
    nature: dict[str, str] = {}


class SeuilVente(SchemaDjango):
    """Bloc `seuil` de Django : le poids de vente de l'espèce (≠ seuil d'une alerte)."""

    poids_vente_g: Optional[float] = None
    atteint: bool
    fin_cycle_possible: bool
    date_premiere_pesee_au_seuil: Optional[date] = None


class ProchainePesee(SchemaDjango):
    numero: int
    jour_cible: int
    date_prevue: date
    jours_restants: int
    en_retard: bool
    jours_de_retard: int


class Calendrier(SchemaDjango):
    prochaine_pesee: Optional[ProchainePesee] = None  # None : plus de pesée prévue


# --- Alertes (catalogue unique de Django, apps/grossissement/alertes.py) ----------


class SeuilAlerte(SchemaDjango):
    """La limite explicite franchie, définie dans Django (jamais par le service IA)."""

    valeur: float
    unite: str
    # PROVISOIRE tant que l'exploitation ne l'a pas validée : le LLM doit le dire.
    statut: Literal["PROVISOIRE", "VALIDE"]
    source: str


class Alerte(SchemaDjango):
    """Alerte produite par Django. Même forme pour tous les codes."""

    code: str
    # Literal = liste fermée de valeurs autorisées (niveaux du catalogue Django).
    niveau: Literal["info", "attention", "critique"]
    message: str
    seuil: SeuilAlerte
    # Faits propres à chaque code (mesure, heure, dénominateur…) : dictionnaire libre,
    # transmis tel quel au LLM. Les clés de chaque code sont fixées par Django.
    valeurs: dict[str, Any]


# --- Contexte d'élevage : agrégats sur une fenêtre (7 jours par défaut) -----------


class Periode(SchemaDjango):
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None


class Statistiques(SchemaDjango):
    """min / moyenne / max des valeurs présentes ; tout à None si aucune mesure."""

    min: Optional[float] = None
    moyenne: Optional[float] = None
    max: Optional[float] = None
    nombre: int


class AutreLot(SchemaDjango):
    code: str
    espece: str


class Bassin(SchemaDjango):
    reference: str
    categorie: str
    capacite_poissons: Optional[int] = None
    effectif_vivant_total: int
    taux_occupation_pct: Optional[float] = None
    especes_presentes: list[str]
    bassin_mixte: bool
    autres_lots: list[AutreLot]


class OxygeneAubeMin(SchemaDjango):
    valeur_mg_l: Optional[float] = None
    date_heure_mesure: Optional[datetime] = None
    nombre_mesures_aube: int


class DerniereMesure(SchemaDjango):
    date_heure_mesure: datetime
    ph: Optional[float] = None
    ammoniac_mg_l: Optional[float] = None
    ammoniac_toxique_estime_mg_l: Optional[float] = None
    nitrite_mg_l: Optional[float] = None
    nitrate_mg_l: Optional[float] = None


class Eau(Periode):
    nombre_mesures: int
    oxygene_mg_l: Statistiques
    temperature_eau_c: Statistiques
    oxygene_aube_min: OxygeneAubeMin
    derniere_mesure: Optional[DerniereMesure] = None  # None : aucune mesure sur la fenêtre


class Alimentation(Periode):
    # BASSIN : la provende est saisie par bassin ; dans un bassin mixte, elle n'est
    # pas attribuable au lot (le LLM ne doit pas la rapporter à ce lot seul).
    perimetre: str
    bassin_mixte: bool
    nombre_distributions: int
    types_provende: list[str]
    quantite_totale_kg: Optional[float] = None
    jours_nourris: int
    moyenne_kg_par_jour_nourri: Optional[float] = None


class Repartition(SchemaDjango):
    libelle: str
    quantite: int


class Morts(SchemaDjango):
    total: Optional[int] = None  # None = aucune saisie (inconnu), jamais « zéro mort »
    jours_avec_saisie: int
    par_cause: list[Repartition]
    sans_cause: Optional[int] = None


class Pertes(SchemaDjango):
    total: Optional[int] = None
    jours_avec_saisie: int
    par_categorie: list[Repartition]
    sans_categorie: Optional[int] = None


class MortalitePertes(Periode):
    morts: Morts
    pertes: Pertes


class PointCroissance(SchemaDjango):
    date: date
    jour_de_cycle: int
    poids_moyen_g: float
    gmq_periode: Optional[float] = None


class TendanceCroissance(Periode):
    nombre_pesees_valides: int
    points: list[PointCroissance]


class ContexteElevage(Periode):
    fenetre_jours: int
    bassin: Bassin
    eau: Eau
    alimentation: Alimentation
    mortalite_pertes: MortalitePertes
    tendance_croissance: TendanceCroissance


# --- Réponse complète de la route contexte-ia ------------------------------------


class ContexteLot(SchemaDjango):
    lot: Lot
    dernieres_valeurs: Optional[DernieresValeurs] = None  # None si aucune pesée
    alertes: list[Alerte]
    seuil: SeuilVente
    calendrier: Calendrier
    contexte_elevage: ContexteElevage
