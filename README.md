# Saathi - Mental Health Support Chatbot

A Flask-based web application providing mental health support for college students.

## Features

- AI-powered chat interface for mental health first-aid
- Quick assessment tools (PHQ-2, GAD-2)
- Resource recommendations
- Emergency contact information
- Responsive design for all devices

## Quick Start (Manual Run)

### Option 1: One-Click Launcher (Windows)
Double-click [`run.bat`](file:///d:/Mental_Health_Support_g/Mental_Health_Support/run.bat) in the project root.

### Option 2: PowerShell / Terminal
1. Open PowerShell or Command Prompt in `D:\Mental_Health_Support_g\Mental_Health_Support`:
   ```powershell
   cd D:\Mental_Health_Support_g\Mental_Health_Support
   ```
2. Activate the virtual environment:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
   *(or in Command Prompt: `venv\Scripts\activate.bat`)*
3. Start the Flask server:
   ```powershell
   python app.py
   ```
4. Open your browser to:
   - **Home Page:** [http://127.0.0.1:5000](http://127.0.0.1:5000)
   - **Saathi AI Chatbot:** [http://127.0.0.1:5000/chatbot.html](http://127.0.0.1:5000/chatbot.html)

To stop the server at any time, press `Ctrl + C` in the terminal window.

## Project Structure

- `app.py` - Flask web server & API endpoints (`/chat`, `/screener`, `/resources`)
- `models/` - Local GGUF models (`Llama-3.2-3B-Instruct-Q4_0.gguf`)
- `utils/chatbot_helpers.py` - Llama 3.2 inference engine & crisis guardrails
- `utils/assessment_tools.py` - GAD-2 & PHQ-2 mental health screeners
- `templates/` - HTML views (Home, Chatbot, Doctors/Therapists, Resources, Meditation, Sleep, etc.)
- `static/` - Stylesheets (`style.css`), client-side scripts (`script.js`), and media
- `run.bat` - Quick double-click launcher script

## Important Notes

- Powered by local Meta Llama 3.2 3B Instruct running via `llama-cpp-python`
- All chat data stays 100% private and offline on your computer
- This is an educational first-aid support system; always refer to professional crisis helplines (112 / 14416) in emergencies.