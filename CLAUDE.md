# Contexte du projet – Service IA Fish Farm

> **Référence : le manuel de stage** (`manuel_stage/Manuel_eBIHAR_etu_001644.docx`, sections
> « Intégration des LLM », « Architecture logicielle », « Service IA et modèle de langage »).
> C'est le document lu par le jury : en cas de doute, le manuel prime sur ce fichier
> et sur `AI/AI_architecture.md` (plan Sprint 1, antérieur au manuel).

## 1. Présentation

Fish Farm est une plateforme de gestion piscicole (Fish Farm Anosy) : API Django, frontend
Next.js, base PostgreSQL. On y intègre un service IA qui **explique en langage naturel**
les indicateurs et les alertes produits par la plateforme et propose des actions.

L'IA est un **outil d'aide à la décision** : elle ne prend aucune décision métier, et
**la plateforme doit rester utilisable sans elle** (coupure, coût, indisponibilité du LLM).

## 2. Architecture générale

Trois logiciels indépendants, qui ne communiquent que par des **API REST en JSON** :

**Django – Backend principal (source de vérité)**
- Utilisateurs, authentification JWT, matrice de permissions (`PermissionMatrice`).
- Données métier, règles de gestion, PostgreSQL.
- **Calcule les indicateurs** (poids moyen, gain de poids, GMQ, biomasse, ICA, survie).
- **Produit les alertes à seuils** (ex. `PESEE_EN_RETARD`, `POIDS_VENTE_ATTEINT`).
- Historise les données et les indicateurs (`IndicateurLot`).

**FastAPI – Service IA (ce dépôt)**
- **Ne fait aucun calcul et aucune détection** : il interprète ce que Django a produit.
- Reçoit de Django l'identifiant d'un lot **et l'alerte à expliquer**.
- **Récupère lui-même** auprès de l'API Django les indicateurs du lot, ses alertes et son
  contexte d'élevage.
- Orchestre l'analyse avec un workflow LangGraph.
- Appelle le LLM via un **client isolé** : **Google Gemini pour les tests**,
  **GPT-6.2 Sol en production** ; changer de modèle ne doit pas modifier le workflow.
- Valide la réponse avec Pydantic avant de la renvoyer.

## 3. Principe de fonctionnement

1. L'utilisateur demande l'explication d'une alerte depuis le frontend.
2. Django vérifie ses droits.
3. Django appelle la route d'analyse du service IA avec `lot_id` + l'alerte à expliquer.
4. Le service IA récupère auprès de Django les indicateurs, alertes et contexte du lot.
5. Le workflow LangGraph prépare le contexte, appelle le LLM, vérifie la réponse.
6. Pydantic valide la structure.
7. FastAPI renvoie le résultat à Django, qui le transmet au frontend.

## 4. Organisation du service (4 couches)

| Couche | Rôle | Dossier |
|---|---|---|
| API | Route d'analyse (lot + alerte), `/health` | `app/api/`, `app/main.py` |
| Services | Client HTTP vers l'API Django (indicateurs, alertes, contexte) | `app/services/` |
| Workflow | Graphe LangGraph | `app/workflows/` |
| Client LLM | Abstraction du fournisseur (Gemini / GPT-6.2 Sol) | `app/ai/` |

Schémas Pydantic : `app/schemas/`. Configuration : `app/core/config.py`.

## 5. Workflow LangGraph (3 étapes contrôlées)

1. `prepare_context` : construit le contexte (indicateurs, alerte, contexte d'élevage) et
   les **consignes métier propres au type d'alerte**.
2. `call_llm` : appelle le modèle via le client LLM.
3. `validate_response` : vérifie et met en forme la réponse.

## 6. Format de la réponse (3 parties)

- **Constat** : ce que montrent les indicateurs et l'alerte (faits uniquement).
- **Explication** : causes possibles, formulées comme des hypothèses.
- **Action proposée** : recommandation cohérente avec les données et les règles métier.

## 7. Règles d'architecture

- Django est l'unique source de vérité ; le service IA ne recalcule pas les indicateurs et
  n'accède jamais directement à la base (lecture via l'API Django uniquement).
- Une alerte repose toujours sur un seuil ou une règle explicite **définis côté Django**.
- Le LLM n'invente ni valeurs, ni seuils, ni alertes, ni causes présentées comme certaines ;
  il ne recalcule pas et ne modifie pas les indicateurs fournis.
- Les causes non confirmées par les données sont présentées comme des hypothèses.
- **Seuls des indicateurs agrégés quittent la plateforme**, jamais les données brutes.
- L'offre gratuite de Gemini autorise Google à réutiliser les données : **uniquement des
  données de test** avec Gemini.
- Les réponses du LLM sont structurées et validées avant usage.
- En cas d'échec du LLM, renvoyer une erreur propre : la plateforme fonctionne sans l'IA.
- Priorités : sécurité, validation des entrées, gestion des erreurs, séparation des
  responsabilités. Pas de RAG ni d'auto-hébergement du modèle à ce stade.

## 8. État actuel du code (à rattraper par rapport au manuel)

Réalisé : structure du projet, `/health`, route `POST /api/v1/ai/analyze` (étape 1 terminée), configuration (`pydantic-settings`), tests pytest,
conteneur Docker.

Sources de données (contrat `SourceDonnees`, choix par `SOURCE_DONNEES` dans `.env`) :
- `app/services/source_django.py` : `SourceDjango`, client HTTP de la route `contexte-ia`
  (login / refresh JWT avec rotation, délai `DJANGO_TIMEOUT_S`, erreurs →
  `SourceIndisponible` → 503 `DONNEES_INDISPONIBLES`). `SOURCE_DONNEES=django`.
- Données simulées (`SOURCE_DONNEES=simulee`, défaut ; les tests les imposent via
  `tests/conftest.py`) :
- `app/mock_data.py` : 6 lots-scénarios au format de la route Django `contexte-ia`
  (LOT001 normal, LOT002 pesée en retard, LOT003 poids de vente atteint, LOT006
  mortalité critique + oxygène bas + température élevée, LOT007 ammoniac / ammoniac
  toxique / nitrite en bassin mixte, LOT009 données incomplètes), cohérents avec les
  seuils PROVISOIRES en base Django.
- `app/services/source_simulee.py` : `SourceSimulee`, implémentation du contrat
  `SourceDonnees.recuperer_contexte` (`app/services/source_donnees.py`).
- L'ancien calculateur de KPI (`kpi_calculator.py`), `data_loader.py` et
  `analysis_service.py` ont été supprimés (2026-11-25) : contraires au manuel.

Route Django lue par le service IA :
`GET /api/v1/grossissement/lots-grossissement/{id}/contexte-ia/?date_reference=YYYY-MM-DD`.
Schémas : `app/schemas/contexte_ia.py` (`ContexteLot`). Le contrat Django est copié dans
`tests/donnees/contexte_ia.exemple.json` : s'il change côté Django, le recopier et
relancer les tests. Codes d'alerte (10) : `PESEE_EN_RETARD`, `POIDS_VENTE_ATTEINT`,
`OXYGENE_BAS`, `TEMPERATURE_ELEVEE`, `TEMPERATURE_BASSE`, `AMMONIAC_ELEVE`,
`AMMONIAC_TOXIQUE`, `NITRITE_ELEVE`, `NITRATE_ELEVE`, `MORTALITE_ELEVEE` ; niveaux
`info` / `attention` / `critique`.

## 9. Décisions prises (2026-11-25)

1. **Authentification FastAPI → Django : compte de service.** Un utilisateur Django dédié,
   en lecture seule, dont les identifiants sont dans le `.env` du service IA (jamais versionnés).
   FastAPI obtient un JWT via `POST /api/auth/login/` et le renouvelle via
   `POST /api/auth/refresh/` (SimpleJWT).
2. **Alertes : d'abord simulées, puis mises en place proprement dans Django avant l'intégration.**
   - Les alertes simulées vivent dans les **données simulées au format de la réponse Django**
     (`suivi`), pas dans une logique de détection FastAPI : le service IA les lit, il ne les
     calcule pas. Le passage aux vraies données ne change donc que la source.
   - Les alertes de mortalité, d'oxygène et de température seront ensuite implémentées
     **dans Django**, avec des seuils explicites.
3. **Contexte d'élevage** : les routes Django à utiliser seront identifiées et, si besoin,
   créées pendant l'étape 2 (voir la feuille de route).

## 10. Feuille de route (implémentation progressive)

Chaque tâche est livrée avec ses tests et validée (`pytest` vert) avant la suivante.

**Étape 1 – Service IA complet sur données simulées (FastAPI)**
- [x] 1.1 Schémas Pydantic (`app/schemas/suivi.py`, `app/schemas/analyse.py`) : requête d'analyse (`lot_id`, code de l'alerte), données de suivi
      au format Django (`lot`, `dernieres_valeurs`, `alertes`), réponse
      (constat / explication / action proposée).
- [x] 1.2 Source de données abstraite + implémentation simulée : réécrire `mock_data.py` au
      format `suivi` de Django, avec des alertes réelles (`PESEE_EN_RETARD`,
      `POIDS_VENTE_ATTEINT`) et simulées (mortalité, oxygène, température), sur plusieurs
      lots-scénarios. Retirer `kpi_calculator.py` (contraire au manuel).
- [x] 1.3 Client LLM abstrait : un faux client déterministe pour les tests, puis Gemini
      (`app/ai/` : `client_llm.py`, `faux_client.py`, `client_langchain.py`, `fabrique.py`).
      Client générique (`init_chat_model`) : **changer de modèle = changer `LLM_MODEL`**
      (format `fournisseur:modele`, ex. `google_genai:gemini-2.5-flash`,
      `openai:gpt-6.2-sol`) et `LLM_API_KEY` dans `.env`. Pour un nouveau fournisseur,
      ajouter son connecteur LangChain à `requirements.txt` (ex. `langchain-openai`).
- [x] 1.4 Workflow LangGraph en 3 étapes (`prepare_context`, `call_llm`, `validate_response`),
      avec les consignes métier par type d'alerte (`app/workflows/` : `analyse_alerte.py`,
      `consignes.py`, `contexte.py`). Contenu métier des consignes à faire valider par
      l'exploitation.
- [x] 1.5 Route `POST /api/v1/ai/analyze` + gestion d'erreurs (lot ou alerte inconnus, LLM
      indisponible → erreur propre, la plateforme reste utilisable).

**Étape 2 – Alertes et contexte d'élevage côté Django (avant l'intégration)**
- [x] 2.1 Nettoyer les alertes existantes : catalogue unique (code, niveau, message, seuil,
      valeurs), même format partout (Django : `apps/grossissement/alertes.py`).
- [x] 2.2 Ajouter les alertes de mortalité, d'oxygène et de température avec des seuils
      explicites et configurables, et les tests Django correspondants.
      Fait : modèle `SeuilAlerte` (`apps/monitoring`, valeurs PROVISOIRES, modifiables dans
      l'admin), niveau `critique`, codes `OXYGENE_BAS`, `TEMPERATURE_ELEVEE`,
      `TEMPERATURE_BASSE`, `MORTALITE_ELEVEE`, et en plus `AMMONIAC_ELEVE`,
      `AMMONIAC_TOXIQUE`, `NITRITE_ELEVE`, `NITRATE_ELEVE`. `seuil` = {valeur, unite,
      statut, source}. Reste : afficher `critique` dans le frontend.
- [x] 2.3 Contexte d'élevage : identifier les routes existantes (`/api/v1/environnement/`,
      `/api/v1/provende/`, `/api/v1/effectifs/`), décider de ce qui est transmis (agrégats
      seulement) et créer, si besoin, une route agrégée dédiée au service IA.
      Fait : `GET /api/v1/grossissement/lots-grossissement/{id}/contexte-ia/?date_reference=`
      → blocs du suivi (`lot`, `dernieres_valeurs`, `alertes`, `seuil`,
      `calendrier.prochaine_pesee`) + `contexte_elevage` (7 jours : bassin, eau,
      alimentation, mortalite_pertes, tendance_croissance). Aucun texte libre ni identité.
      Contrat : `docs/contrats/contexte_ia.exemple.json` (dépôt Django). C'est la route que
      le client Django (3.2) appellera.
- [x] 2.4 Aligner les données simulées FastAPI sur le format final des alertes.
      Fait : schémas `contexte_ia.py`, données simulées, contexte du LLM (avec
      `contexte_elevage`), consignes pour les 10 codes + règles « critique »,
      « seuil PROVISOIRE », âge des mesures, bassin mixte.
- [ ] Avant 3.4 : le frontend doit afficher le niveau `critique` (aujourd'hui affiché en
      vert comme une information, `GrossissementDashboard.tsx`).

**Étape 3 – Intégration FastAPI ↔ Django**
- [x] 3.1 Compte de service Django (rôle en lecture seule, accès limité aux routes utiles).
      Fait : rôle technique `Service IA` (hors `TOUS`, seule action `contexte_ia`, invisible
      et non attribuable par l'API), commande `python manage.py creer_compte_service_ia`
      (`--rotation`, `--desactiver`). Jeton d'accès JWT : 30 min (refresh 7 j, rotation).
      Identifiants à mettre dans le `.env` du service IA (jamais versionné).
- [x] 3.2 Client HTTP Django dans le service IA (login/refresh JWT, délais d'expiration,
      erreurs) : il remplace la source simulée sans changer le workflow.
      Fait : `SourceDjango` + tests avec un faux Django (`httpx.MockTransport`).
      Django accepte les hôtes `host.docker.internal` et `backend` depuis le 2026-11-26
      (`DJANGO_ALLOWED_HOSTS`, commit backend 65c9263). Test réel
      (`tests/test_source_django_reel.py`) réussi le 2026-11-26 sur le lot réel GR-2026-0003
      (login JWT, lecture et validation du contexte-ia, 404 sur un lot inexistant).
      Garde-fou : `APP_ENV=production` + Gemini → le service refuse de démarrer.
- [x] 3.3 Un seul `docker-compose` : frontend (3000), backend (8000), service IA (**pas 8000**,
      ex. 8001), PostgreSQL, sur un réseau commun.
      Fait : `J:\M2\fish_farm_project\project\docker-compose.yml`, versionné par un petit
      dépôt « plateforme » dans le dossier parent (qui ignore les 3 dépôts ; mot de passe
      PostgreSQL dans `project/.env`, non versionné ; voir son README.md). Réseau `fish-farm`,
      service IA sur le port **8001** (Dockerfile aussi), `DJANGO_API_URL=http://backend:8000`,
      volume PostgreSQL existant réutilisé. Frontend lancé sous Windows par défaut
      (`npx next dev --turbopack`) : dans Docker il rame (profil `frontend-docker` en option).
- [ ] 3.4 Django appelle la route d'analyse du service IA.
      Partie service IA faite (2026-11-26) : secret partagé `AI_SERVICE_TOKEN` vérifié dans
      l'en-tête `X-Service-Token` (`app/api/securite.py`, `secrets.compare_digest`) : absent
      ou faux → 401 `APPELANT_NON_AUTORISE` ; non configuré → 503 `SERVICE_NON_CONFIGURE`
      (la route se ferme) ; `/health` reste libre. Reste : partie Django (appel à
      `http://ai-service:8001` avec le secret) et frontend (niveau `critique`).
      Production plus tard : ne pas publier le port 8001 (réseau interne seulement).

**Étape 4 – Interface**
- [ ] 4.1 Bouton « Expliquer l'alerte » dans Next.js et affichage de la réponse en 3 parties.

## 11. Points encore ouverts

- (Décidé le 2026-11-26) **Django → FastAPI** : secret partagé (`X-Service-Token`) ;
  réseau interne seulement en production.
- **Seuils** des alertes de mortalité, d'oxygène et de température : valeurs à valider avec
  l'exploitation (dépendent de l'espèce et du stade).
- (Réglé le 2026-11-26, tâche 3.1) rôle dédié `Service IA` ; jeton d'accès JWT ramené de
  15 jours à 30 minutes.

## 12. Consignes de développement

Agis comme un développeur Python/FastAPI expérimenté, spécialisé dans les services IA.

**Je suis encore apprenti** et je veux renforcer mes compétences en IA générative :
- Guide-moi de la manière la plus pédagogique et la plus simple possible.
- Avance par petites étapes, en expliquant chaque notion nouvelle (Pydantic, LangGraph,
  prompts, client LLM…) avec des mots simples et un exemple tiré du projet.
- Après chaque étape, explique clairement **quoi** (ce qui a été fait), **pourquoi** (le
  besoin, le lien avec le manuel) et **comment** (le fonctionnement du code, les fichiers).
- Montre-moi comment vérifier par moi-même (commandes, ce qu'on doit voir).

- Respecte l'architecture ci-dessus et la structure de fichiers existante.
- Réutilise les composants existants ; pas de dépendances inutiles ni de duplication.
- Signale toute ambiguïté métier susceptible de changer le comportement attendu.
- Pour chaque fonctionnalité : rôle en bref, code complet commenté sur les parties
  importantes, changements Docker / dépendances, tests automatisés, commandes de test.
- Avance par étapes mais efficacement, sans demander validation à chaque petite étape.
- Ne modifie pas arbitrairement l'architecture ni les règles métier.

## 13. Commandes

```powershell
docker compose build                                   # si requirements.txt change
docker compose run --rm ai-service python -m pytest -v # tests (111 passent, 6 réels ignorés, au 2026-11-26)
# Appel RÉEL au modèle de LLM_MODEL (réseau + quota ; données simulées uniquement) :
docker compose run --rm -e TEST_LLM_REEL=1 ai-service python -m pytest tests/test_client_llm_reel.py -v -s
# Lecture RÉELLE du backend Django (compte de service dans .env ; n'appelle pas le LLM) :
docker compose run --rm -e TEST_DJANGO_REEL=1 -e TEST_DJANGO_LOT_ID=1 ai-service python -m pytest tests/test_source_django_reel.py -v -s
```
