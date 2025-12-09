import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional

DB_FILE = 'sprintsync.db'

def init_db():
    """Initialize the database tables."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    # 1. Teams Table (The Core Tenant)
    c.execute('''CREATE TABLE IF NOT EXISTS teams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        jira_project_key TEXT DEFAULT '',
        slack_webhook TEXT DEFAULT '',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')
    
    # 2. Automation Rules (Linked to Team)
    c.execute('''CREATE TABLE IF NOT EXISTS rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        team_id INTEGER,
        name TEXT NOT NULL,
        meeting_url TEXT,
        channel TEXT,
        mode TEXT, -- 'Manual' or 'Auto'
        FOREIGN KEY(team_id) REFERENCES teams(id)
    )''')
    
    # 3. Activity Log (History)
    c.execute('''CREATE TABLE IF NOT EXISTS activity (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        team_id INTEGER,
        activity_type TEXT, -- 'Jira Digest' or 'Standup Summary'
        status TEXT, -- 'Sent', 'Draft'
        details TEXT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(team_id) REFERENCES teams(id)
    )''')
    
    # Seed default team if empty
    c.execute("SELECT count(*) FROM teams")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO teams (name, jira_project_key) VALUES (?, ?)", 
                 ("BRANDCON Squad", "BRANDCON"))
        team_id = c.lastrowid
        # Seed default rule
        c.execute("INSERT INTO rules (team_id, name, channel, mode) VALUES (?, ?, ?, ?)",
                 (team_id, "Daily Standup", "#engineering-daily", "Manual Review"))
                 
    conn.commit()
    conn.close()

# --- TEAM OPERATIONS ---
def get_all_teams() -> List[Dict]:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM teams")
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def create_team(name: str):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO teams (name) VALUES (?)", (name,))
    conn.commit()
    conn.close()

def get_team_config(team_id: int) -> Dict:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM teams WHERE id = ?", (team_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else {}

def update_team_config(team_id: int, jira_key: str = None, webhook: str = None):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    if jira_key:
        c.execute("UPDATE teams SET jira_project_key = ? WHERE id = ?", (jira_key, team_id))
    if webhook:
        c.execute("UPDATE teams SET slack_webhook = ? WHERE id = ?", (webhook, team_id))
    conn.commit()
    conn.close()

# --- RULE OPERATIONS ---
def get_rules(team_id: int) -> List[Dict]:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM rules WHERE team_id = ?", (team_id,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_rule(team_id: int, name: str, url: str, channel: str, mode: str):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO rules (team_id, name, meeting_url, channel, mode) VALUES (?, ?, ?, ?, ?)",
             (team_id, name, url, channel, mode))
    conn.commit()
    conn.close()

def delete_rule(rule_id: int):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
    conn.commit()
    conn.close()

# --- ACTIVITY LOG ---
def log_activity(team_id: int, type: str, status: str, details: str):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO activity (team_id, activity_type, status, details) VALUES (?, ?, ?, ?)",
             (team_id, type, status, details))
    conn.commit()
    conn.close()

def get_recent_activity(team_id: int, limit: int = 5) -> List[Dict]:
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM activity WHERE team_id = ? ORDER BY timestamp DESC LIMIT ?", (team_id, limit))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

