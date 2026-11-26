"""Données simulées au FORMAT DE LA ROUTE DJANGO `contexte-ia`.

GET /api/v1/grossissement/lots-grossissement/{id}/contexte-ia/?date_reference=2026-10-31
Contrat : fish_farm-backend/docs/contrats/contexte_ia.exemple.json.

Règles de cette simulation :
- Toutes les valeurs (GMQ, taux de mortalité, NH3 estimé, agrégats…) sont écrites
  « en dur », comme si Django les avait calculées. Le service IA ne recalcule RIEN.
- Les alertes sont celles que Django produirait avec les seuils PROVISOIRES en base
  (modèle `SeuilAlerte`) : mêmes codes, niveaux, messages, `seuil` et `valeurs`.
- Les dates suivent le calendrier de pesées de Django (J30, J60, puis tous les 15 j).
- Données de TEST uniquement (règle Gemini, CLAUDE.md § 7).

Scénarios (date de référence 2026-10-31, fenêtre du contexte 2026-10-25 → 2026-10-31) :
- LOT001 : situation normale, aucune alerte ;
- LOT002 : pesée en retard ;
- LOT003 : poids de vente atteint ;
- LOT006 : mortalité critique + oxygène bas à l'aube + température élevée ;
- LOT007 : ammoniac, ammoniac toxique, nitrite, bassin mixte ;
- LOT009 : données incomplètes (aucune pesée, aucune mesure, aucune saisie).
"""

FENETRE = {"date_debut": "2026-10-25", "date_fin": "2026-10-31"}
RAPPORT = "Rapport seuils Anosy (nov. 2026)"


def _stats(minimum, moyenne, maximum, nombre):
    return {"min": minimum, "moyenne": moyenne, "max": maximum, "nombre": nombre}


STATS_VIDES = _stats(None, None, None, 0)


def _seuil(valeur, unite, source, statut="PROVISOIRE"):
    return {"valeur": valeur, "unite": unite, "statut": statut, "source": source}


def _seuil_vente(poids_vente_g, atteint=False, date_pesee=None):
    return {
        "poids_vente_g": poids_vente_g,
        "atteint": atteint,
        "fin_cycle_possible": atteint,
        "date_premiere_pesee_au_seuil": date_pesee,
    }


def _prochaine_pesee(numero, jour_cible, date_prevue, jours_restants, jours_de_retard=0):
    return {
        "prochaine_pesee": {
            "numero": numero,
            "jour_cible": jour_cible,
            "date_prevue": date_prevue,
            "jours_restants": jours_restants,
            "en_retard": jours_de_retard > 0,
            "jours_de_retard": jours_de_retard,
        }
    }


def _nature():
    return {"poids_moyen": "mesuré sur échantillon", "biomasse_kg": "estimée"}


def _aucune_mortalite_saisie():
    return {
        **FENETRE,
        "morts": {"total": None, "jours_avec_saisie": 0, "par_cause": [], "sans_cause": None},
        "pertes": {
            "total": None, "jours_avec_saisie": 0, "par_categorie": [], "sans_categorie": None,
        },
    }


CONTEXTES_SIMULES = {
    # --- LOT001 : situation normale, aucune alerte ----------------------------------
    1: {
        "lot": {
            "id": 1, "code": "LOT001", "espece": "TILAPIA", "id_bassin": 1,
            "reference_bassin": "B01", "statut": "ACTIF", "date_entree": "2026-09-01",
            "jour_de_cycle": 60, "effectif_initial": 5000, "poids_moyen_initial": 15.0,
            "effectif_vivant_actuel": 4900, "evacuation_requise": False,
        },
        "dernieres_valeurs": {
            "date_pesee": "2026-10-31", "jour_de_cycle": 60, "effectif_vivant": 4900,
            "poids_moyen": 77.0, "biomasse_kg": 377.3, "gmq_periode": 1.07,
            "gmq_cumule": 1.03, "ic_periode": 1.6, "ic_cumule": 1.5,
            "provende_periode_kg": 210.0, "nature": _nature(),
        },
        "alertes": [],
        "seuil": _seuil_vente(250),
        "calendrier": _prochaine_pesee(3, 75, "2026-11-15", 15),
        "contexte_elevage": {
            "fenetre_jours": 7, **FENETRE,
            "bassin": {
                "reference": "B01", "categorie": "GROSSISSEMENT", "capacite_poissons": 8000,
                "effectif_vivant_total": 4900, "taux_occupation_pct": 61.25,
                "especes_presentes": ["TILAPIA"], "bassin_mixte": False, "autres_lots": [],
            },
            "eau": {
                **FENETRE, "nombre_mesures": 7,
                "oxygene_mg_l": _stats(4.2, 5.8, 7.4, 7),
                "temperature_eau_c": _stats(27.0, 28.6, 30.5, 7),
                "oxygene_aube_min": {
                    "valeur_mg_l": 4.2, "date_heure_mesure": "2026-10-28T06:00:00+03:00",
                    "nombre_mesures_aube": 5,
                },
                "derniere_mesure": {
                    "date_heure_mesure": "2026-10-31T06:00:00+03:00", "ph": 7.4,
                    "ammoniac_mg_l": 0.0, "ammoniac_toxique_estime_mg_l": 0.0,
                    "nitrite_mg_l": 0.0, "nitrate_mg_l": 5.0,
                },
            },
            "alimentation": {
                **FENETRE, "perimetre": "BASSIN", "bassin_mixte": False,
                "nombre_distributions": 7, "types_provende": ["CROISSANCE"],
                "quantite_totale_kg": 49.0, "jours_nourris": 7,
                "moyenne_kg_par_jour_nourri": 7.0,
            },
            "mortalite_pertes": {
                **FENETRE,
                "morts": {"total": 6, "jours_avec_saisie": 4, "par_cause": [], "sans_cause": 6},
                "pertes": {
                    "total": None, "jours_avec_saisie": 0, "par_categorie": [],
                    "sans_categorie": None,
                },
            },
            "tendance_croissance": {
                "date_debut": "2026-10-01", "date_fin": "2026-10-31",
                "nombre_pesees_valides": 2,
                "points": [
                    {"date": "2026-10-01", "jour_de_cycle": 30, "poids_moyen_g": 45.0,
                     "gmq_periode": 1.0},
                    {"date": "2026-10-31", "jour_de_cycle": 60, "poids_moyen_g": 77.0,
                     "gmq_periode": 1.07},
                ],
            },
        },
    },
    # --- LOT002 : pesée en retard ---------------------------------------------------
    2: {
        "lot": {
            "id": 2, "code": "LOT002", "espece": "CARPE", "id_bassin": 2,
            "reference_bassin": "B02", "statut": "ACTIF", "date_entree": "2026-08-28",
            "jour_de_cycle": 64, "effectif_initial": 4000, "poids_moyen_initial": 18.0,
            "effectif_vivant_actuel": 3880, "evacuation_requise": False,
        },
        "dernieres_valeurs": {
            "date_pesee": "2026-09-27", "jour_de_cycle": 30, "effectif_vivant": 3920,
            "poids_moyen": 48.0, "biomasse_kg": 188.16, "gmq_periode": 1.0,
            "gmq_cumule": 1.0, "ic_periode": 1.7, "ic_cumule": 1.7,
            "provende_periode_kg": 95.0, "nature": _nature(),
        },
        "alertes": [
            {
                "code": "PESEE_EN_RETARD",
                "niveau": "attention",
                "message": "La pesée prévue le 2026-10-27 n'a pas été saisie.",
                "seuil": _seuil(
                    0, "jour",
                    "Règle interne du calendrier des pesées (TOLERANCE_RETARD_PESEE_JOURS)",
                ),
                "valeurs": {"date_prevue": "2026-10-27", "jours_de_retard": 4},
            }
        ],
        "seuil": _seuil_vente(300),
        "calendrier": _prochaine_pesee(2, 60, "2026-10-27", 0, jours_de_retard=4),
        "contexte_elevage": {
            "fenetre_jours": 7, **FENETRE,
            "bassin": {
                "reference": "B02", "categorie": "GROSSISSEMENT", "capacite_poissons": 6000,
                "effectif_vivant_total": 3880, "taux_occupation_pct": 64.67,
                "especes_presentes": ["CARPE"], "bassin_mixte": False, "autres_lots": [],
            },
            "eau": {
                # Seuls l'oxygène, la température et le pH ont été mesurés (pas de bandelette).
                **FENETRE, "nombre_mesures": 3,
                "oxygene_mg_l": _stats(4.8, 5.4, 6.1, 3),
                "temperature_eau_c": _stats(26.5, 27.2, 28.0, 3),
                "oxygene_aube_min": {
                    "valeur_mg_l": 4.8, "date_heure_mesure": "2026-10-29T05:45:00+03:00",
                    "nombre_mesures_aube": 2,
                },
                "derniere_mesure": {
                    "date_heure_mesure": "2026-10-31T07:00:00+03:00", "ph": 7.3,
                    "ammoniac_mg_l": None, "ammoniac_toxique_estime_mg_l": None,
                    "nitrite_mg_l": None, "nitrate_mg_l": None,
                },
            },
            "alimentation": {
                **FENETRE, "perimetre": "BASSIN", "bassin_mixte": False,
                "nombre_distributions": 6, "types_provende": ["CROISSANCE"],
                "quantite_totale_kg": 42.0, "jours_nourris": 6,
                "moyenne_kg_par_jour_nourri": 7.0,
            },
            "mortalite_pertes": {
                **FENETRE,
                "morts": {
                    "total": 9, "jours_avec_saisie": 3,
                    "par_cause": [{"libelle": "Maladie", "quantite": 4}], "sans_cause": 5,
                },
                "pertes": {
                    "total": 3, "jours_avec_saisie": 1,
                    "par_categorie": [{"libelle": "Prédation", "quantite": 3}],
                    "sans_categorie": 0,
                },
            },
            "tendance_croissance": {
                "date_debut": "2026-09-27", "date_fin": "2026-09-27",
                "nombre_pesees_valides": 1,
                "points": [
                    {"date": "2026-09-27", "jour_de_cycle": 30, "poids_moyen_g": 48.0,
                     "gmq_periode": 1.0},
                ],
            },
        },
    },
    # --- LOT003 : poids de vente atteint --------------------------------------------
    3: {
        "lot": {
            "id": 3, "code": "LOT003", "espece": "TILAPIA", "id_bassin": 3,
            "reference_bassin": "B03", "statut": "ACTIF", "date_entree": "2026-06-03",
            "jour_de_cycle": 150, "effectif_initial": 3000, "poids_moyen_initial": 20.0,
            "effectif_vivant_actuel": 2790, "evacuation_requise": False,
        },
        "dernieres_valeurs": {
            "date_pesee": "2026-10-28", "jour_de_cycle": 147, "effectif_vivant": 2790,
            "poids_moyen": 262.0, "biomasse_kg": 730.98, "gmq_periode": 1.71,
            "gmq_cumule": 1.65, "ic_periode": 1.9, "ic_cumule": 1.7,
            "provende_periode_kg": 125.0, "nature": _nature(),
        },
        "alertes": [
            {
                "code": "POIDS_VENTE_ATTEINT",
                "niveau": "info",
                "message": (
                    "Le poids moyen a atteint 262 g, au-delà du seuil de 250 g : "
                    "fin de cycle possible."
                ),
                "seuil": _seuil(
                    250, "g",
                    "Seuil de vente à confirmer par l'exploitation (SEUIL_POIDS_VENTE_G)",
                ),
                "valeurs": {"poids_moyen_g": 262.0, "date_pesee": "2026-10-28"},
            }
        ],
        "seuil": _seuil_vente(250, atteint=True, date_pesee="2026-10-28"),
        "calendrier": _prochaine_pesee(8, 150, "2026-10-31", 0),
        "contexte_elevage": {
            "fenetre_jours": 7, **FENETRE,
            "bassin": {
                "reference": "B03", "categorie": "GROSSISSEMENT", "capacite_poissons": 4000,
                "effectif_vivant_total": 2790, "taux_occupation_pct": 69.75,
                "especes_presentes": ["TILAPIA"], "bassin_mixte": False, "autres_lots": [],
            },
            "eau": {
                **FENETRE, "nombre_mesures": 7,
                "oxygene_mg_l": _stats(3.6, 5.1, 6.8, 7),
                "temperature_eau_c": _stats(27.5, 28.4, 30.0, 7),
                "oxygene_aube_min": {
                    "valeur_mg_l": 3.6, "date_heure_mesure": "2026-10-30T05:30:00+03:00",
                    "nombre_mesures_aube": 4,
                },
                "derniere_mesure": {
                    "date_heure_mesure": "2026-10-31T07:00:00+03:00", "ph": 7.5,
                    "ammoniac_mg_l": 0.0, "ammoniac_toxique_estime_mg_l": 0.0,
                    "nitrite_mg_l": 0.0, "nitrate_mg_l": 8.0,
                },
            },
            "alimentation": {
                **FENETRE, "perimetre": "BASSIN", "bassin_mixte": False,
                "nombre_distributions": 7, "types_provende": ["FINITION"],
                "quantite_totale_kg": 70.0, "jours_nourris": 7,
                "moyenne_kg_par_jour_nourri": 10.0,
            },
            "mortalite_pertes": {
                **FENETRE,
                "morts": {"total": 2, "jours_avec_saisie": 2, "par_cause": [], "sans_cause": 2},
                "pertes": {
                    "total": None, "jours_avec_saisie": 0, "par_categorie": [],
                    "sans_categorie": None,
                },
            },
            "tendance_croissance": {
                "date_debut": "2026-10-01", "date_fin": "2026-10-28",
                "nombre_pesees_valides": 9,
                "points": [
                    {"date": "2026-10-01", "jour_de_cycle": 120, "poids_moyen_g": 214.0,
                     "gmq_periode": 1.6},
                    {"date": "2026-10-16", "jour_de_cycle": 135, "poids_moyen_g": 241.5,
                     "gmq_periode": 1.83},
                    {"date": "2026-10-28", "jour_de_cycle": 147, "poids_moyen_g": 262.0,
                     "gmq_periode": 1.71},
                ],
            },
        },
    },
    # --- LOT006 : mortalité critique + oxygène bas + température élevée -------------
    6: {
        "lot": {
            "id": 6, "code": "LOT006", "espece": "TILAPIA", "id_bassin": 6,
            "reference_bassin": "B06", "statut": "ACTIF", "date_entree": "2026-10-01",
            "jour_de_cycle": 30, "effectif_initial": 10000, "poids_moyen_initial": 20.0,
            "effectif_vivant_actuel": 8700, "evacuation_requise": False,
        },
        "dernieres_valeurs": {
            "date_pesee": "2026-10-31", "jour_de_cycle": 30, "effectif_vivant": 8700,
            "poids_moyen": 38.0, "biomasse_kg": 330.6, "gmq_periode": 0.6,
            "gmq_cumule": 0.6, "ic_periode": 3.22, "ic_cumule": 3.22,
            "provende_periode_kg": 420.0, "nature": _nature(),
        },
        # Ordre de Django : la plus grave d'abord.
        "alertes": [
            {
                "code": "MORTALITE_ELEVEE",
                "niveau": "critique",
                "message": (
                    "Mortalité élevée : 260 morts du 2026-10-27 au 2026-10-31, soit 2,9 % "
                    "de l'effectif au début de la période (8960) ; seuil critique : ≥ 2,5 %."
                ),
                "seuil": _seuil(2.5, "%", f"{RAPPORT} : MPO Pacifique (2,5 %/5 j, saumon)"),
                "valeurs": {
                    "regle": "GLISSANTE",
                    "morts": 260,
                    "taux_pct": 2.9,
                    "date_debut": "2026-10-27",
                    "date_fin": "2026-10-31",
                    "fenetre_jours": 5,
                    "jours_avec_saisie": 5,
                    "denominateur": {"valeur": 8960, "type": "effectif_debut_fenetre"},
                    "nombre_minimal_morts": None,
                },
            },
            {
                # Mesure de l'aube : une mesure normale l'après-midi ne l'efface pas.
                "code": "OXYGENE_BAS",
                "niveau": "attention",
                "message": (
                    "Oxygène dissous mesuré à 1,8 mg/L à l'aube le 2026-10-31 à 05:30, "
                    "sous le seuil d'attention de 3 mg/L."
                ),
                "seuil": _seuil(3.0, "mg/L", f"{RAPPORT} : Boyd & Hanson 2010 ; SRAC 283"),
                "valeurs": {
                    "valeur_mg_l": 1.8,
                    "date_heure_mesure": "2026-10-31T05:30:00+03:00",
                    "moment": "AUBE",
                    "age_heures": 12.5,
                    "groupe_especes": "TILAPIA",
                    "stade": "GROSSISSEMENT",
                    "niveau_releve": False,
                },
            },
            {
                "code": "TEMPERATURE_ELEVEE",
                "niveau": "attention",
                "message": (
                    "Température de l'eau mesurée à 34 °C l'après-midi le 2026-10-31 à "
                    "14:00, seuil d'attention : ≥ 32 °C."
                ),
                "seuil": _seuil(
                    32.0, "°C", f"{RAPPORT} : UCC (optimum 27–32 °C) ; FAO T8389E ; SRAC 280 ; OMAFRA",
                ),
                "valeurs": {
                    "valeur_c": 34.0,
                    "date_heure_mesure": "2026-10-31T14:00:00+03:00",
                    "moment": "APRES_MIDI",
                    "age_heures": 4.0,
                    "groupe_especes": "TILAPIA",
                    "stade": "GROSSISSEMENT",
                    "a_confirmer": False,
                },
            },
        ],
        "seuil": _seuil_vente(250),
        "calendrier": _prochaine_pesee(2, 60, "2026-11-30", 30),
        "contexte_elevage": {
            "fenetre_jours": 7, **FENETRE,
            "bassin": {
                "reference": "B06", "categorie": "GROSSISSEMENT", "capacite_poissons": 12000,
                "effectif_vivant_total": 8700, "taux_occupation_pct": 72.5,
                "especes_presentes": ["TILAPIA"], "bassin_mixte": False, "autres_lots": [],
            },
            "eau": {
                **FENETRE, "nombre_mesures": 9,
                "oxygene_mg_l": _stats(1.8, 3.9, 6.2, 9),
                "temperature_eau_c": _stats(29.5, 32.1, 34.0, 9),
                "oxygene_aube_min": {
                    "valeur_mg_l": 1.8, "date_heure_mesure": "2026-10-31T05:30:00+03:00",
                    "nombre_mesures_aube": 4,
                },
                "derniere_mesure": {
                    "date_heure_mesure": "2026-10-31T14:00:00+03:00", "ph": 7.0,
                    "ammoniac_mg_l": None, "ammoniac_toxique_estime_mg_l": None,
                    "nitrite_mg_l": None, "nitrate_mg_l": None,
                },
            },
            "alimentation": {
                **FENETRE, "perimetre": "BASSIN", "bassin_mixte": False,
                "nombre_distributions": 7, "types_provende": ["CROISSANCE"],
                "quantite_totale_kg": 98.0, "jours_nourris": 7,
                "moyenne_kg_par_jour_nourri": 14.0,
            },
            "mortalite_pertes": {
                **FENETRE,
                "morts": {
                    "total": 290, "jours_avec_saisie": 7,
                    "par_cause": [
                        {"libelle": "Asphyxie", "quantite": 180},
                        {"libelle": "Maladie", "quantite": 40},
                    ],
                    "sans_cause": 70,
                },
                "pertes": {
                    "total": None, "jours_avec_saisie": 0, "par_categorie": [],
                    "sans_categorie": None,
                },
            },
            "tendance_croissance": {
                "date_debut": "2026-10-31", "date_fin": "2026-10-31",
                "nombre_pesees_valides": 1,
                "points": [
                    {"date": "2026-10-31", "jour_de_cycle": 30, "poids_moyen_g": 38.0,
                     "gmq_periode": 0.6},
                ],
            },
        },
    },
    # --- LOT007 : ammoniac, ammoniac toxique et nitrite, bassin mixte ---------------
    7: {
        "lot": {
            "id": 7, "code": "LOT007", "espece": "CARPE", "id_bassin": 7,
            "reference_bassin": "B07", "statut": "ACTIF", "date_entree": "2026-08-17",
            "jour_de_cycle": 75, "effectif_initial": 2500, "poids_moyen_initial": 25.0,
            "effectif_vivant_actuel": 2440, "evacuation_requise": False,
        },
        "dernieres_valeurs": {
            "date_pesee": "2026-10-16", "jour_de_cycle": 60, "effectif_vivant": 2450,
            "poids_moyen": 110.0, "biomasse_kg": 269.5, "gmq_periode": 1.5,
            "gmq_cumule": 1.42, "ic_periode": 2.4, "ic_cumule": 2.1,
            "provende_periode_kg": 160.0, "nature": _nature(),
        },
        "alertes": [
            {
                "code": "AMMONIAC_ELEVE",
                "niveau": "critique",
                "message": (
                    "Ammoniac (azote ammoniacal total) mesuré à 1,5 mg/L l'après-midi le "
                    "2026-10-31 à 15:00, seuil critique : > 0,25 mg/L."
                ),
                "seuil": _seuil(
                    0.25, "mg/L",
                    "Exploitation (règle « avoisiner 0 ») ; Kubitza 2026 (GSA) ; "
                    "MSD Vet Manual ; FAO AC175E",
                ),
                "valeurs": {
                    "valeur_mg_l": 1.5,
                    "date_heure_mesure": "2026-10-31T15:00:00+03:00",
                    "moment": "APRES_MIDI",
                    "age_heures": 3.0,
                    "groupe_especes": "MIXTE",
                    "stade": "GROSSISSEMENT",
                },
            },
            {
                "code": "AMMONIAC_TOXIQUE",
                "niveau": "critique",
                "message": (
                    "Ammoniac toxique (NH3) estimé à 0,3448 mg/L l'après-midi le 2026-10-31 "
                    "à 15:00 (ammoniac total 1,5 mg/L, pH 8,6, eau à 29 °C : 22,98 % sous "
                    "forme toxique), seuil critique : ≥ 0,05 mg/L."
                ),
                "seuil": _seuil(
                    0.05, "mg/L",
                    "Kubitza 2026 (GSA) ; MSD Vet Manual ; Emerson et al. 1975 (calcul du NH3)",
                ),
                "valeurs": {
                    "valeur_mg_l": 0.3448,
                    "ammoniac_total_mg_l": 1.5,
                    "ph": 8.6,
                    "temperature_c": 29.0,
                    "part_nh3_pct": 22.98,
                    "date_heure_mesure": "2026-10-31T15:00:00+03:00",
                    "moment": "APRES_MIDI",
                    "age_heures": 3.0,
                    "groupe_especes": "MIXTE",
                    "stade": "GROSSISSEMENT",
                },
            },
            {
                "code": "NITRITE_ELEVE",
                "niveau": "attention",
                "message": (
                    "Nitrite mesuré à 0,15 mg/L l'après-midi le 2026-10-31 à 15:00, "
                    "seuil d'attention : > 0 mg/L."
                ),
                "seuil": _seuil(
                    0.0, "mg/L",
                    "Exploitation (règle « avoisiner 0 ») ; FAO AC175E (Wickins 1982) ; "
                    "UF/IFAS ; Kubitza 2026 (GSA)",
                ),
                "valeurs": {
                    "valeur_mg_l": 0.15,
                    "date_heure_mesure": "2026-10-31T15:00:00+03:00",
                    "moment": "APRES_MIDI",
                    "age_heures": 3.0,
                    "groupe_especes": "MIXTE",
                    "stade": "GROSSISSEMENT",
                },
            },
        ],
        "seuil": _seuil_vente(300),
        "calendrier": _prochaine_pesee(3, 75, "2026-10-31", 0),
        "contexte_elevage": {
            "fenetre_jours": 7, **FENETRE,
            "bassin": {
                "reference": "B07", "categorie": "GROSSISSEMENT", "capacite_poissons": 5000,
                "effectif_vivant_total": 3640, "taux_occupation_pct": 72.8,
                "especes_presentes": ["CARPE", "TILAPIA"], "bassin_mixte": True,
                "autres_lots": [{"code": "LOT008", "espece": "TILAPIA"}],
            },
            "eau": {
                **FENETRE, "nombre_mesures": 5,
                "oxygene_mg_l": _stats(4.4, 5.6, 6.5, 5),
                "temperature_eau_c": _stats(26.5, 27.8, 29.0, 5),
                "oxygene_aube_min": {
                    "valeur_mg_l": 4.4, "date_heure_mesure": "2026-10-29T06:00:00+03:00",
                    "nombre_mesures_aube": 3,
                },
                "derniere_mesure": {
                    "date_heure_mesure": "2026-10-31T15:00:00+03:00", "ph": 8.6,
                    "ammoniac_mg_l": 1.5, "ammoniac_toxique_estime_mg_l": 0.3448,
                    "nitrite_mg_l": 0.15, "nitrate_mg_l": 12.0,
                },
            },
            "alimentation": {
                # Bassin mixte : provende de TOUT le bassin, non attribuable au seul LOT007.
                **FENETRE, "perimetre": "BASSIN", "bassin_mixte": True,
                "nombre_distributions": 14, "types_provende": ["CROISSANCE"],
                "quantite_totale_kg": 210.0, "jours_nourris": 7,
                "moyenne_kg_par_jour_nourri": 30.0,
            },
            "mortalite_pertes": {
                **FENETRE,
                "morts": {"total": 8, "jours_avec_saisie": 3, "par_cause": [], "sans_cause": 8},
                "pertes": {
                    "total": None, "jours_avec_saisie": 0, "par_categorie": [],
                    "sans_categorie": None,
                },
            },
            "tendance_croissance": {
                "date_debut": "2026-09-16", "date_fin": "2026-10-16",
                "nombre_pesees_valides": 2,
                "points": [
                    {"date": "2026-09-16", "jour_de_cycle": 30, "poids_moyen_g": 65.0,
                     "gmq_periode": 1.33},
                    {"date": "2026-10-16", "jour_de_cycle": 60, "poids_moyen_g": 110.0,
                     "gmq_periode": 1.5},
                ],
            },
        },
    },
    # --- LOT009 : données incomplètes (aucune pesée, aucune mesure, aucune saisie) --
    9: {
        "lot": {
            "id": 9, "code": "LOT009", "espece": "TILAPIA", "id_bassin": 9,
            "reference_bassin": "B09", "statut": "ACTIF", "date_entree": "2026-09-24",
            "jour_de_cycle": 37, "effectif_initial": 3000, "poids_moyen_initial": None,
            "effectif_vivant_actuel": 3000, "evacuation_requise": False,
        },
        "dernieres_valeurs": None,
        "alertes": [
            {
                "code": "PESEE_EN_RETARD",
                "niveau": "attention",
                "message": "La pesée prévue le 2026-10-24 n'a pas été saisie.",
                "seuil": _seuil(
                    0, "jour",
                    "Règle interne du calendrier des pesées (TOLERANCE_RETARD_PESEE_JOURS)",
                ),
                "valeurs": {"date_prevue": "2026-10-24", "jours_de_retard": 7},
            }
        ],
        "seuil": _seuil_vente(250),
        "calendrier": _prochaine_pesee(1, 30, "2026-10-24", 0, jours_de_retard=7),
        "contexte_elevage": {
            "fenetre_jours": 7, **FENETRE,
            "bassin": {
                "reference": "B09", "categorie": "GROSSISSEMENT", "capacite_poissons": 4000,
                "effectif_vivant_total": 3000, "taux_occupation_pct": 75.0,
                "especes_presentes": ["TILAPIA"], "bassin_mixte": False, "autres_lots": [],
            },
            "eau": {
                **FENETRE, "nombre_mesures": 0,
                "oxygene_mg_l": STATS_VIDES,
                "temperature_eau_c": STATS_VIDES,
                "oxygene_aube_min": {
                    "valeur_mg_l": None, "date_heure_mesure": None, "nombre_mesures_aube": 0,
                },
                "derniere_mesure": None,
            },
            "alimentation": {
                **FENETRE, "perimetre": "BASSIN", "bassin_mixte": False,
                "nombre_distributions": 0, "types_provende": [],
                "quantite_totale_kg": None, "jours_nourris": 0,
                "moyenne_kg_par_jour_nourri": None,
            },
            "mortalite_pertes": _aucune_mortalite_saisie(),
            "tendance_croissance": {
                "date_debut": None, "date_fin": None,
                "nombre_pesees_valides": 0, "points": [],
            },
        },
    },
}
