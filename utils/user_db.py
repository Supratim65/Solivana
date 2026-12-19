import json
import os
from werkzeug.security import generate_password_hash, check_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'instance', 'users.json')

def init_user_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if not os.path.exists(DB_PATH):
        # Default demo student account
        default_users = {
            "student@solivana.edu": {
                "name": "Aarav Sharma",
                "email": "student@solivana.edu",
                "password_hash": generate_password_hash("password123"),
                "student_id": "SOL-2026-4412",
                "department": "Computer Science & Engineering",
                "year": "3rd Year"
            }
        }
        with open(DB_PATH, 'w', encoding='utf-8') as f:
            json.dump(default_users, f, indent=2)

def load_users():
    init_user_db()
    try:
        with open(DB_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}

def save_users(users):
    init_user_db()
    with open(DB_PATH, 'w', encoding='utf-8') as f:
        json.dump(users, f, indent=2)

def get_user_by_email(email):
    users = load_users()
    return users.get(email.lower().strip())

def register_student(name, email, password, student_id, department, year):
    email = email.lower().strip()
    users = load_users()
    if email in users:
        return False, "An account with this email already exists."
    
    users[email] = {
        "name": name.strip(),
        "email": email,
        "password_hash": generate_password_hash(password),
        "student_id": student_id.strip(),
        "department": department.strip(),
        "year": year.strip()
    }
    save_users(users)
    return True, "Registration successful! You can now log in."

def verify_student(login_identifier, password):
    login_identifier = login_identifier.strip().lower()
    users = load_users()
    
    # Allow login by email or student_id
    user = None
    for u in users.values():
        if u.get('email', '').lower() == login_identifier or u.get('student_id', '').lower() == login_identifier:
            user = u
            break
            
    if not user:
        return None, "Invalid email/student ID or password."
    
    if not check_password_hash(user['password_hash'], password):
        return None, "Invalid email/student ID or password."
        
    return {
        "name": user["name"],
        "email": user["email"],
        "student_id": user["student_id"],
        "department": user["department"],
        "year": user["year"]
    }, "Login successful."
