@echo off
title Solivana Mental Health Support Server
echo ========================================================
echo Starting Solivana & Saathi Mental Health Chatbot Server...
echo ========================================================

:: Navigate to script directory
cd /d "%~dp0"

:: Activate virtual environment
call venv\Scripts\activate.bat

:: Start Flask application
echo Running Flask on http://127.0.0.1:5000 ...
python app.py

pause
