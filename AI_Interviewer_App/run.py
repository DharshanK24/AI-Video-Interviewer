import os
import sys
import subprocess

current_dir = os.path.dirname(os.path.abspath(__file__))

# Find Python in venv
venv_python = os.path.abspath(os.path.join(current_dir, "..", "venv", "Scripts", "python.exe"))
if not os.path.exists(venv_python):
    venv_python = os.path.abspath(os.path.join(current_dir, "venv", "Scripts", "python.exe"))
if not os.path.exists(venv_python):
    venv_python = sys.executable

app_py = os.path.join(current_dir, "app.py")

print("=========================================================")
print("🤖 Launching AI Video Interviewer Server...")
print(f"📍 Python Interpreter: {venv_python}")
print(f"📍 Application: {app_py}")
print("=========================================================")

subprocess.run([venv_python, app_py])
