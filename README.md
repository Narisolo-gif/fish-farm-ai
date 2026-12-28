# Fish Farm – service IA

Service FastAPI qui explique les alertes piscicoles à partir des données calculées par
le backend Django. Il aide l'utilisateur à comprendre une alerte ; il ne remplace pas
les règles métier et ne décide pas à la place de l'exploitant.

## Architecture et branchement

La plateforme est composée de trois applications indépendantes :

| Application | Rôle | Adresse locale |
|---|---|---|
| [Backend Django](../fish_farm-backend/README.md) | Source de vérité : données, indicateurs, alertes et droits | `http://localhost:8000` |
| **Ce service FastAPI** | Récupère le contexte Django et demande une explication au LLM | `http://localhost:8001` |
| [Frontend Next.js](../fish_farm-frontend/README.md) | Interface utilisateur ; communique avec Django | `http://localhost:3000` |

Le parcours d'une demande est le suivant :

1. Django vérifie les droits de l'utilisateur et envoie `lot_id` et `code_alerte` au
   service IA.
2. Le service IA lit le contexte du lot auprès de Django, avec le compte de service
   en lecture seule.
3. Le workflow prépare le contexte, appelle le modèle configuré, puis valide la réponse.
4. Le service renvoie à Django un constat, une explication et une action proposée.
   Django transmet le résultat au frontend.

Le frontend ne doit pas appeler le service IA directement. Django reste l'unique source
de vérité ; ce service ne calcule aucun indicateur et ne détecte aucune alerte. Si le
service IA ou le modèle est indisponible, la plateforme principale doit rester utilisable.

## Démarrage de la plateforme

Pour lancer ensemble PostgreSQL, Django et le service IA, utiliser le compose commun
depuis le dossier parent qui contient les trois dépôts :

```powershell
Set-Location ..
Copy-Item .env.example .env   # première utilisation ; renseigner les identifiants PostgreSQL
# Vérifier aussi fish_farm-backend/.env et fish-farm-ai/.env avant de démarrer
docker compose up -d --build
```

Le compose commun est documenté dans le [README de la plateforme](../README.md). Il attend
aussi la configuration propre de Django (`fish_farm-backend/.env`) et de l'IA
(`fish-farm-ai/.env`). Le frontend se lance séparément sous Windows ; voir son
[README](../fish_farm-frontend/README.md).

### Configuration du service IA

Créer `fish-farm-ai/.env` (ce fichier est ignoré par Git) avec les paramètres nécessaires.
Exemple pour le développement avec la source Django :

```dotenv
APP_ENV=development

# Fournisseur et nom du modèle ; la clé doit correspondre au fournisseur choisi.
LLM_MODEL=google_genai:gemini-2.5-flash
LLM_API_KEY=remplacer-par-une-cle-de-test
LLM_TIMEOUT_S=30

# Source de données et adresse de Django vue depuis le réseau Docker commun.
SOURCE_DONNEES=django
DJANGO_API_URL=http://backend:8000
DJANGO_SERVICE_USERNAME=remplacer-par-le-compte-de-service
DJANGO_SERVICE_PASSWORD=remplacer-par-son-mot-de-passe
DJANGO_TIMEOUT_S=10

# Secret partagé avec Django pour authentifier les appels entrants.
AI_SERVICE_TOKEN=remplacer-par-un-secret-aleatoire-long
```

`AI_SERVICE_TOKEN` doit avoir exactement la même valeur dans `fish_farm-backend/.env`.
Pour en générer un localement :

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Le nom du modèle suit la forme `fournisseur:modele`. Gemini est prévu pour les données
de test seulement : le service refuse de démarrer avec Gemini si `APP_ENV=production`.
Le connecteur OpenAI n'est pas installé dans les dépendances actuelles ; pour utiliser un
modèle OpenAI, ajouter d'abord `langchain-openai` à `requirements.txt`, puis reconstruire
le conteneur. Ne mettez jamais de clé ou de mot de passe dans Git.

Le compte Django doit être un compte de service dédié, limité à la lecture du contexte IA.
Après le démarrage du backend, le créer depuis le dossier parent avec :

```powershell
docker compose exec backend python manage.py creer_compte_service_ia
```

Le nom par défaut est `service-ia` ; si la commande génère un mot de passe, elle ne
l'affiche qu'une fois. Le copier immédiatement dans `DJANGO_SERVICE_PASSWORD` du `.env`
IA. Ensuite, recréer le conteneur IA pour charger les nouvelles variables :

```powershell
docker compose up -d --force-recreate ai-service
```

Pour renouveler le mot de passe : `docker compose exec backend python manage.py creer_compte_service_ia --rotation`,
puis mettre à jour le `.env` IA et recréer le conteneur.

### Source simulée

Pour travailler sans backend, configurer `SOURCE_DONNEES=simulee` (valeur par défaut).
Les scénarios de démonstration sont dans `app/mock_data.py`. Les tests utilisent toujours
la source simulée et ne contactent ni Django ni le LLM réel, sauf les tests explicitement
marqués « réels ».

## Vérifier et utiliser l'API

Le service écoute sur le port **8001** (le port 8000 est réservé à Django).

- `GET http://localhost:8001/health` : vérifie que le service répond.
- `GET http://localhost:8001/docs` : documentation interactive OpenAPI.
- `POST http://localhost:8001/api/v1/ai/analyze` : analyse protégée par l'en-tête
  `X-Service-Token`.

Corps JSON attendu pour l'analyse :

```json
{
  "lot_id": 2,
  "code_alerte": "PESEE_EN_RETARD"
}
```

La réponse contient `lot_id`, `code_alerte` et `analyse` avec les champs `constat`,
`explication` et `action_proposee`. L'en-tête `X-Service-Token` doit contenir le secret
partagé configuré dans les deux services ; `/health` reste libre.

## Tests

Depuis le dossier parent et avec les conteneurs configurés :

```powershell
docker compose run --rm ai-service python -m pytest -v
```

Les tests qui appellent réellement le fournisseur LLM ou le backend Django sont opt-in ;
ils nécessitent un réseau, les identifiants appropriés et des données de test :

```powershell
docker compose run --rm -e TEST_LLM_REEL=1 ai-service python -m pytest tests/test_client_llm_reel.py -v -s
docker compose run --rm -e TEST_DJANGO_REEL=1 -e TEST_DJANGO_LOT_ID=1 ai-service python -m pytest tests/test_source_django_reel.py -v -s
```

## Organisation du code

```text
app/
  api/         Routes FastAPI, dépendances et sécurité des appels entrants
  ai/          Interface et implémentations des clients LLM
  core/        Configuration chargée depuis l'environnement ou `.env`
  schemas/     Contrats Pydantic des requêtes, réponses et données Django
  services/    Sources de données simulée et Django
  workflows/   Étapes LangGraph et consignes métier par alerte
tests/         Tests unitaires, API, intégration simulée et tests réels opt-in
```

Le contrat Django consommé par `SourceDjango` est la route
`GET /api/v1/grossissement/lots-grossissement/{id}/contexte-ia/`. Si son format change
côté backend, mettre à jour le schéma `app/schemas/contexte_ia.py` et l'exemple de contrat
dans `tests/donnees/contexte_ia.exemple.json`, puis lancer les tests.
