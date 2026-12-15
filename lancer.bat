
@echo off
title Tixora - Demarrage

cd /d "%~dp0"

echo ============================
echo         TIXORA
echo ============================
echo.

echo Verification de Python...
py --version

if errorlevel 1 (
    echo ERREUR : Python est introuvable.
    pause
    exit /b
)

if not exist ".env" (
    echo ERREUR : le fichier .env est manquant.
    echo Copiez .env.example vers .env et configurez vos identifiants.
    pause
    exit /b 1
)

echo.
echo Verification des dependances...
py -c "import flask, dotenv, flask_limiter"

if errorlevel 1 (
    echo ERREUR : des dependances sont manquantes.
    echo Installez-les avec : py -m pip install -r requirements.txt
    pause
    exit /b 1
)

py -c "from dotenv import dotenv_values; c=dotenv_values('.env'); assert c.get('MYSQL_USER') and c.get('MYSQL_PASSWORD')"

if errorlevel 1 (
    echo ERREUR : MYSQL_USER et MYSQL_PASSWORD doivent etre configures dans .env.
    echo Consultez README.md pour creer le compte MySQL de l'application.
    pause
    exit /b 1
)

echo.
echo Demarrage de Flask...

start "" /min cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:5000/login"

py app.py

echo.
echo Le serveur est arrete.
pause
