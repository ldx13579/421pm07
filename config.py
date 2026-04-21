import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'bus_system_secret_key_2024'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///bus_system.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    ADMIN_PASSWORD = 'admin123'
