import subprocess
import sqlite3
import urllib.request
import urllib.error
from bs4 import BeautifulSoup
import time

def verify_and_clean():
    conn = sqlite3.connect('data/jobfight.db')
    cur = conn.cursor()
    
    iteration = 0
    while iteration < 5:
        iteration += 1
        print(f"--- Iteration {iteration} ---")
        cmd = [
            "python3", "tools/jobfight_mailer.py",
            "--to", "Amnazeeshan1811@gmail.com",
            "--name", "Amna",
            "--roles", "data analyst,data analysis,data analytics,software developer,software engineer,software intern,python developer,java developer,sql developer,backend developer,full stack,web developer,database,educator,teacher",
            "--location", "remote,india",
            "--db", "--top", "25", "--dry-run"
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        
        with open('out/email_Amnazeeshan1811.html') as f:
            soup = BeautifulSoup(f.read(), 'html.parser')
            
        dead_urls = []
        for a in soup.find_all('a', href=True):
            href = a['href']
            # Only check job links
            if 'apply' in href.lower() or 'job' in href.lower() or 'internship' in href.lower() or 'internshala.com' in href.lower() or 'linkedin.com/jobs' in href.lower() or 'unstop.com' in href.lower():
                if 'company/job-fight' in href:
                    continue
                try:
                    req = urllib.request.Request(href, method='HEAD', headers={'User-Agent':'Mozilla/5.0'})
                    urllib.request.urlopen(req, timeout=5)
                    print(f"✅ 200 {href[:60]}")
                except urllib.error.HTTPError as e:
                    print(f"❌ {e.code} {href[:60]}")
                    if e.code in [404, 410]:
                        dead_urls.append(href)
                except Exception as e:
                    print(f"⚠️ ERR {str(e)[:30]} {href[:60]}")
                    
        if not dead_urls:
            print("All links verified!")
            break
            
        print(f"Expiring {len(dead_urls)} dead links...")
        for url in dead_urls:
            cur.execute("UPDATE jobs SET status='expired' WHERE apply_url = ?", (url,))
            if cur.rowcount == 0:
                base_url = url.split('?')[0]
                cur.execute("UPDATE jobs SET status='expired' WHERE apply_url LIKE ?", (base_url + '%',))
        conn.commit()
        time.sleep(2)

verify_and_clean()
