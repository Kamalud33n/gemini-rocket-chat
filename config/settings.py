import os
from typing import Dict, Any

class Settings:
    def __init__(self):
        # Rocket.Chat Configuration
        self.ROCKETCHAT_WEBHOOK_SECRET = os.getenv("ROCKETCHAT_WEBHOOK_SECRET", "7868986555...")
        self.ROCKETCHAT_URL = os.getenv("ROCKETCHAT_URL", "http://localhost:3000")
        self.ROCKETCHAT_ADMIN_USER_ID = os.getenv("ROCKETCHAT_ADMIN_USER_ID", "qmkGLCRTQo3E5HR2G")
        self.ROCKETCHAT_ADMIN_AUTH_TOKEN = os.getenv("ROCKETCHAT_ADMIN_AUTH_TOKEN", "RD284ORZvA4X4KF4k8ppGO6gL9F8wU-JAtOYjxFDUHE")
        
        # RASA Configuration
        self.RASA_SERVER_URL = os.getenv("RASA_SERVER_URL", "http://localhost:5005/webhooks/rest/webhook")
        self.RASA_MODEL_URL = os.getenv("RASA_MODEL_URL", "http://localhost:5005/model/parse")
        self.RASA_CONFIDENCE_THRESHOLD = float(os.getenv("RASA_CONFIDENCE_THRESHOLD", "0.6"))
        
        # RAG Configuration
        self.FAISS_DATA_PATH = os.getenv("FAISS_DATA_PATH", "faiss_data")
        self.JSON_KNOWLEDGE_PATH = os.getenv("JSON_KNOWLEDGE_PATH", "/home/glaston/Pictures/livechat/xero_zoho_doc.json")
        self.GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AIzaSyBffwjzk1BQrpn7tvLo1Z_5f8f-EylKs70")
        self.SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.30"))
        
        # Email Configuration
        self.SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        self.SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
        self.SMTP_USERNAME = os.getenv("SMTP_USERNAME", "glastonr@smackcoders.com")
        self.SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "jkzj jhlf vaus jmoo")
        self.EMAIL_FROM = os.getenv("EMAIL_FROM", "glastonr@smackcoders.com")
        self.EMAIL_TO = os.getenv("EMAIL_TO", "glastondon@gmail.com")
        
        # Database Configuration
        self.POSTGRES_CONFIG = {
            "host": os.getenv("POSTGRES_HOST", "localhost"),
            "port": int(os.getenv("POSTGRES_PORT", "5432")),
            "database": os.getenv("POSTGRES_DATABASE", "botrocket"),
            "user": os.getenv("POSTGRES_USER", "postgres"),
            "password": os.getenv("POSTGRES_PASSWORD", "7868986555...")
        }
    
    def get_postgres_dsn(self) -> str:
        return f"postgresql://{self.POSTGRES_CONFIG['user']}:{self.POSTGRES_CONFIG['password']}@{self.POSTGRES_CONFIG['host']}:{self.POSTGRES_CONFIG['port']}/{self.POSTGRES_CONFIG['database']}"

settings = Settings()