from typing import Literal, Optional

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration lue dans les variables d'environnement / le fichier .env.

    Ex. : LLM_MODEL=google_genai:gemini-2.5-flash dans .env
          -> settings.llm_model == "google_genai:gemini-2.5-flash".
    """

    app_env: str = "development"

    # --- Modèle de langage ---
    # Format "fournisseur:modele". Changer de modèle = changer cette valeur (+ la clé).
    #   tests      : google_genai:gemini-2.5-flash
    #   production : openai:gpt-6.2-sol   (nécessite le paquet langchain-openai)
    llm_model: str = "google_genai:gemini-2.5-flash"
    llm_api_key: str = ""  # clé du fournisseur choisi ; secret : uniquement dans .env
    llm_timeout_s: float = 30.0  # au-delà, on abandonne : la plateforme ne reste pas bloquée
    llm_temperature: Optional[float] = 0.2  # vide = non envoyé (modèles qui le refusent)

    # --- Source des données du lot ---
    # simulee : app/mock_data.py (développement, tests) ; django : route contexte-ia.
    source_donnees: Literal["simulee", "django"] = "simulee"
    # URL de l'API Django vue DEPUIS le conteneur du service IA :
    #   backend lancé à part sur la machine : http://host.docker.internal:8000
    #   docker-compose commun (tâche 3.3)   : http://backend:8000
    django_api_url: str = "http://host.docker.internal:8000"
    # Compte de service (rôle « Service IA »), créé par
    # `python manage.py creer_compte_service_ia` côté Django ; uniquement dans .env.
    django_service_username: str = ""
    # SecretStr : la valeur est masquée (« ********** ») dans les affichages et les
    # journaux ; on ne la lit qu'au moment du login, avec .get_secret_value().
    django_service_password: SecretStr = SecretStr("")
    django_timeout_s: float = 10.0  # au-delà, Django est jugé indisponible

    # --- Appels entrants (Django -> service IA) ---
    # Secret partagé : Django l'envoie dans l'en-tête X-Service-Token ; même valeur dans
    # le .env de Django (AI_SERVICE_TOKEN). Vide = la route d'analyse refuse TOUT appel.
    # Générer : python -c "import secrets; print(secrets.token_urlsafe(32))"
    ai_service_token: SecretStr = SecretStr("")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("llm_temperature", mode="before")
    @classmethod
    def temperature_vide_vaut_none(cls, valeur):
        return None if valeur == "" else valeur

    @field_validator("llm_model")
    @classmethod
    def modele_avec_fournisseur(cls, valeur: str) -> str:
        # Sans préfixe, LangChain devine le fournisseur et peut se tromper
        # ("gemini-2.5-flash" seul -> Vertex AI au lieu de l'API Gemini).
        fournisseur, separateur, modele = valeur.partition(":")
        if not (fournisseur and separateur and modele):
            raise ValueError(
                f"LLM_MODEL doit avoir la forme 'fournisseur:modele' "
                f"(ex. google_genai:gemini-2.5-flash), reçu : {valeur!r}."
            )
        return valeur

    @model_validator(mode="after")
    def pas_de_gemini_en_production(self):
        # Règle du manuel : l'offre gratuite de Gemini autorise Google à réutiliser les
        # données ; Gemini ne reçoit donc QUE des données de test. En production (vraies
        # données de la ferme), le service refuse de démarrer avec Gemini.
        if self.app_env == "production" and self.llm_model.startswith("google_genai:"):
            raise ValueError(
                "Gemini (google_genai) est réservé aux données de test : "
                "choisissez le modèle de production (ex. openai:gpt-6.2-sol)."
            )
        return self


settings = Settings()
