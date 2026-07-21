import sqlite3
companies = [
    'BairesDev',
    'Vibe On Roads',
    'CloudZapier',
    'Qubixo',
    'Dekhega India',
    'She Can Foundation',
    'Better',
    'NayePankh Foundation',
    'BABY DINO',
    '3infotechsolution',
    'Basti Ki Pathshala',
    'Emoolar Technology',
    'Yamini Super Marts',
    'DeepThought Cultural',
    'Vikalp India',
    'PV Doctor',
    'Jobyaari',
    'QuickHyre'
]
conn = sqlite3.connect('data/jobfight.db')
cur = conn.cursor()
for c in companies:
    cur.execute("UPDATE jobs SET status='expired' WHERE company LIKE ? AND (source='internshala' OR source='linkedin')", ('%'+c+'%',))
    print(f"Expired {cur.rowcount} for {c}")
conn.commit()
