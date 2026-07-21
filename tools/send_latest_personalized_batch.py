from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CUTOFF_IST_START_JULY_14 = "2026-07-13T18:30:00+00:00"

RECIPIENTS = [
    {
        "name": "Varun",
        "email": "varunvashista326@gmail.com",
        "roles": "operations,data analytics,hr",
        "location": "remote,hyderabad,dhanbad",
    },
    {
        "name": "Hamsika",
        "email": "hamsikamettupallisunkireddy@gmail.com",
        "roles": (
            "web,web development,web developer,frontend,front end,full stack,"
            "full-stack,react,angular,vue,javascript,html,css,ui developer,"
            "wordpress,php,node.js,data analytics,data analyst,data science,"
            "business analyst,power bi,tableau,sql"
        ),
        "location": "",
    },
    {
        "name": "Sujal",
        "email": "sujalchhabra91@gmail.com",
        "roles": (
            "database,dba,database engineer,database administrator,software engineer,"
            "software developer,backend,backend developer,backend engineer,full stack,"
            "sql,sql developer,python,python developer,java,java developer,data engineer"
        ),
        "location": "",
    },
    {
        "name": "Israa",
        "email": "israadaassi2004@gmail.com",
        "roles": (
            "ai engineer,ai engineering,machine learning,ml engineer,product manager,"
            "product management,agentic ai,ai agent,nlp,natural language processing,"
            "llm,generative ai,technical consultant,technology consulting,data scientist,"
            "ai developer,data analyst"
        ),
        "location": "tunis,tunisia,remote",
        "boost_aiml": True,
    },
    {
        "name": "Neha",
        "email": "nehabarge1@gmail.com",
        "roles": (
            "data analyst,python developer,python,ai/ml,ai,machine learning,ml engineer,"
            "ai engineer,software developer,software engineer,data scientist,data science"
        ),
        "location": "pune,bengaluru,bangalore,hyderabad,mumbai,remote",
        "boost_aiml": True,
    },
    {
        "name": "Rahul",
        "email": "rahuldubey1807@gmail.com",
        "roles": (
            "data analyst,data analytics,business analyst,business intelligence,bi analyst,"
            "power bi,data science,data scientist,python developer,python,sql developer,"
            "reporting analyst,mis analyst,analytics,data engineer"
        ),
        "location": "remote,gujarat,ahmedabad,pune,bangalore,bengaluru",
    },
    {
        "name": "Samiksha",
        "email": "807samiksha@gmail.com",
        "roles": (
            "software engineer,software developer,sde,software development engineer,"
            "backend developer,backend engineer,backend,frontend developer,frontend engineer,"
            "frontend,full stack developer,full stack,web developer,application developer,"
            "java developer,python developer,software engineer intern,programmer"
        ),
        "location": "remote,karnataka,bangalore,bengaluru,pune",
    },
    {
        "name": "Himanshi",
        "email": "0808himanshisharma@gmail.com",
        "roles": (
            "ai engineer,ai/ml,machine learning,ml engineer,artificial intelligence,"
            "generative ai,genai,gen ai,llm,deep learning,nlp,natural language processing,"
            "data scientist,ai developer,ml,computer vision,mlops,ai intern,ml intern,"
            "ai researcher"
        ),
        "location": "remote,india,bangalore,bengaluru,hyderabad,pune,delhi,mumbai,gurgaon,noida",
        "boost_aiml": True,
        "internships_only": True,
    },
    {
        "name": "Manoj",
        "email": "manojkm3939@gmail.com",
        "roles": (
            "operations,ai operations,operations analyst,business operations,revenue operations,"
            "customer success,product operations,solutions consultant,process improvement,"
            "ai automation,ai workflow,founder's office,trust & safety,research operations,"
            "knowledge operations,operations intern,operations associate,operations executive,"
            "operations generalist"
        ),
        "location": "remote,india,bangalore,bengaluru,hyderabad,pune,delhi,mumbai,gurgaon,noida",
    },
    {
        "name": "Mechanical Engineer",
        "email": "mistb3571@gmail.com",
        "roles": "mechanical",
        "location": "remote,india",
    },
    {
        "name": "T.K. Jha",
        "email": "t.k.jha2905@gmail.com",
        "roles": (
            "vlsi,design verification,rtl,verilog,asic,digital design,soc,physical design,"
            "embedded,embedded systems,electronics,electronics engineering,electrical,firmware,"
            "hardware,iot"
        ),
        "location": "remote,india,bangalore,bengaluru,hyderabad,noida,pune",
        "internships_only": True,
    },
    {
        "name": "Manav",
        "email": "manavn4445@gmail.com",
        "roles": (
            "data analyst,data analytics,business analyst,business analytics,mis,mis executive,"
            "analytics,data science,reporting analyst,bi analyst,business intelligence"
        ),
        "location": "remote,india,bangalore,bengaluru,hyderabad,pune,delhi,mumbai",
    },
    {
        "name": "Natalia",
        "email": "nataliasdrf@gmail.com",
        "roles": (
            "data,dados,data analyst,data analytics,analista de dados,análise de dados,"
            "analysis,analytics,estágio,estagio,business intelligence,bi,analista"
        ),
        "location": "brazil,brasil,remote,são paulo,rio de janeiro,anywhere",
    },
    {
        "name": "Pavithra",
        "email": "pavishreya2005@gmail.com",
        "roles": (
            "data analyst,data analytics,data analysis,data science,data scientist,ai,ai/ml,"
            "machine learning,ml,artificial intelligence,ml engineer,ai engineer,ai developer,"
            "analytics,business analytics,python"
        ),
        "location": "remote,india,chennai,bangalore,bengaluru,hyderabad,coimbatore,tamil nadu,dharmapuri",
        "boost_aiml": True,
        "internships_only": True,
    },
    {
        "name": "Kavana",
        "email": "poojarykavana1@gmail.com",
        "roles": (
            "data science,data scientist,data analyst,data analytics,data analysis,machine learning,"
            "ml,ml engineer,ai,ai/ml,python,sql,data engineer,analytics,business analyst"
        ),
        "location": "remote,india,bangalore,bengaluru,hyderabad,pune,mumbai,delhi,chennai,gurgaon,noida",
        "boost_aiml": True,
        "internships_only": True,
    },
    {
        "name": "Dheeraj",
        "email": "dheerajchandel376@gmail.com",
        "roles": (
            "data analyst,data analytics,data analysis,business analyst,business analytics,bi analyst,"
            "business intelligence,power bi,tableau,sql,python,excel,mis,reporting analyst,"
            "analytics,data engineer"
        ),
        "location": "remote,india,bangalore,bengaluru,hyderabad,pune,mumbai,delhi,gurgaon,noida,chennai",
    },
]


def command_for(recipient: dict, *, send: bool, top: int) -> list[str]:
    cmd = [
        "python3",
        "tools/jobfight_mailer.py",
        "--to",
        recipient["email"],
        "--name",
        recipient["name"],
        "--roles",
        recipient["roles"],
        "--location",
        recipient["location"],
        "--db",
        "--since-iso",
        CUTOFF_IST_START_JULY_14,
        "--top",
        str(top),
        "--sort-latest",
    ]
    if recipient.get("boost_aiml"):
        cmd.append("--boost-aiml")
    if recipient.get("internships_only"):
        cmd.append("--internships-only")
    cmd.append("--send" if send else "--dry-run")
    return cmd


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--send", action="store_true")
    parser.add_argument("--delay", type=float, default=60.0)
    parser.add_argument("--top", type=int, default=20)
    args = parser.parse_args()

    if args.send and not Path.home().joinpath(".jobfight_smtp_pass").exists():
        print("ERROR: ~/.jobfight_smtp_pass is missing", file=sys.stderr)
        return 2

    ok = failed = 0
    for index, recipient in enumerate(RECIPIENTS, start=1):
        print(f"\n=== {index}/{len(RECIPIENTS)} {recipient['name']} <{recipient['email']}> ===")
        result = subprocess.run(
            command_for(recipient, send=args.send, top=args.top),
            cwd=REPO,
            text=True,
            capture_output=True,
        )
        if result.stdout:
            print(result.stdout, end="")
        if result.stderr:
            print(result.stderr, end="", file=sys.stderr)
        if result.returncode == 0:
            ok += 1
            if args.send and index < len(RECIPIENTS):
                print(f"[wait] sleeping {args.delay:.0f}s before next send")
                time.sleep(args.delay)
        else:
            failed += 1
    print(f"\n[latest-batch] {ok} ok, {failed} failed/skipped")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
