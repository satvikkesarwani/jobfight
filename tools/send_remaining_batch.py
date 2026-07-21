import subprocess
import time
import sys

users = [
    ("Varun", "varunvashista326@gmail.com", "operations,data analytics,hr", "remote,hyderabad,dhanbad"),
    ("Hamsika", "hamsikamettupallisunkireddy@gmail.com", "web,web development,web developer,frontend,front end,full stack,full-stack,react,angular,vue,javascript,html,css,ui developer,wordpress,php,node.js,data analytics,data analyst,data science,business analyst,power bi,tableau,sql", ""),
    ("Sujal", "sujalchhabra91@gmail.com", "database,dba,database engineer,database administrator,software engineer,software developer,backend,backend developer,backend engineer,full stack,sql,sql developer,python,python developer,java,java developer,data engineer", ""),
    ("Israa", "israadaassi2004@gmail.com", "ai engineer,ai engineering,machine learning,ml engineer,product manager,product management,agentic ai,ai agent,nlp,natural language processing,llm,generative ai,technical consultant,technology consulting,data scientist,ai developer,data analyst", "tunis,tunisia,remote"),
    ("Neha", "nehabarge1@gmail.com", "data analyst,python developer,python,ai/ml,ai,machine learning,ml engineer,ai engineer,software developer,software engineer,data scientist,data science", "pune,bengaluru,bangalore,hyderabad,mumbai,remote"),
    ("Rahul", "rahuldubey1807@gmail.com", "data analyst,data analytics,business analyst,business intelligence,bi analyst,power bi,data science,data scientist,python developer,python,sql developer,reporting analyst,mis analyst,analytics,data engineer", "remote,gujarat,ahmedabad,pune,bangalore,bengaluru"),
    ("Samiksha", "807samiksha@gmail.com", "software engineer,software developer,sde,software development engineer,backend developer,backend engineer,backend,frontend developer,frontend engineer,frontend,full stack developer,full stack,web developer,application developer,java developer,python developer,software engineer intern,programmer", "remote,karnataka,bangalore,bengaluru,pune"),
    ("Himanshi", "0808himanshisharma@gmail.com", "ai engineer,ai/ml,machine learning,ml engineer,artificial intelligence,generative ai,genai,gen ai,llm,deep learning,nlp,natural language processing,data scientist,ai developer,ml,computer vision,mlops,ai intern,ml intern,ai researcher", "remote,india,bangalore,bengaluru,hyderabad,pune,delhi,mumbai,gurgaon,noida"),
    ("Manoj", "manojkm3939@gmail.com", "operations,ai operations,operations analyst,business operations,revenue operations,customer success,product operations,solutions consultant,process improvement,ai automation,ai workflow,founder's office,trust & safety,research operations,knowledge operations,operations intern,operations associate,operations executive,operations generalist", "remote,india,bangalore,bengaluru,hyderabad,pune,delhi,mumbai,gurgaon,noida")
]

for idx, (name, email, roles, loc) in enumerate(users):
    cmd = [
        "python3", "tools/jobfight_mailer.py",
        "--to", email,
        "--name", name,
        "--roles", roles,
        "--db", "--top", "25", "--send"
    ]
    if loc:
        cmd.extend(["--location", loc])
        
    print(f"Sending to {email} ({idx+1}/{len(users)})...")
    res = subprocess.run(cmd, capture_output=True, text=True)
    print(res.stdout)
    if res.stderr:
        print("ERRORS:", res.stderr, file=sys.stderr)
        
    if idx < len(users) - 1:
        print("Waiting 35 seconds to avoid spam filters...")
        time.sleep(35)
        
print("All done!")
