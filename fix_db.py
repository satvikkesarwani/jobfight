import sqlite3
dead_urls = [
    'https://in.linkedin.com/jobs/view/fullstack-python-developer-remote-work-ref%23296999-at-bairesdev-4440042534',
    'https://internshala.com/internship/detail/work-from-home-full-stack-web-development-internship-at-vibe-on-roads-private-limited1783136576',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-cloudzapier1783286476',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-qubixo1783747632',
    'https://internshala.com/internship/detail/work-from-home-part-time-data-analytics-internship-at-dekhega-india1782984816',
    'https://internshala.com/internship/detail/work-from-home-part-time-data-analytics-internship-at-she-can-foundation1783210484',
    'https://internshala.com/internship/detail/work-from-home-associate-software-engineer-internship-at-better1783281876',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-nayepankh-foundation1783260112',
    'https://internshala.com/internship/detail/work-from-home-database-building-management-internship-at-baby-dino1783128700',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-3infotechsolution1783231824',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-basti-ki-pathshala1783254232',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-emoolar-technology1782984664',
    'https://internshala.com/internship/detail/work-from-home-part-time-data-analytics-internship-at-yamini-super-marts1782986544',
    'https://internshala.com/internship/detail/work-from-home-part-time-data-analytics-internship-at-deepthought-cultural-club1783018100',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-faculty-online-internship-at-vikalp-india-private-limited1783270164',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-pv-doctor-pte-ltd1782866364',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-jobyaari1782893772',
    'https://internshala.com/internship/detail/work-from-home-data-analytics-internship-at-quickhyre1783099996'
]
conn = sqlite3.connect('data/jobfight.db')
cur = conn.cursor()
for url in dead_urls:
    base_url = url.split('?')[0]
    cur.execute("UPDATE jobs SET status='expired' WHERE apply_url LIKE ?", (base_url + '%',))
    print(f"Expired {cur.rowcount} rows for {base_url}")
conn.commit()
