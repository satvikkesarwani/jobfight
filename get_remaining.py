import os
import glob

# The user's removal list
to_remove = """
ujjawalmittal05@gmail.com
worktanujrajput@gmail.com
dineshnirban01@gmail.com
sakshamg62@gmail.com
victor.neisakuolie@gmail.com
abhimanyus0726@gmail.com
vishnumekala108@gmail.com
mehboobkhan04321@gmail.com
Besabathinijahnavi@gmail.com
nitinkumar12082005@gmail.com
niteshraghuwanshi68@gmail.com
sarah.ksomaiya@gmail.com
harsh.jha2024a@vitstudent.ac.in
piyushkorake@gmail.com
yaswanthkumarbotsa@gmail.com
hiteshpatel0674@gmail.com
praveenthakur180109@gmail.com
sujalsonawane28@gmail.com
feyishara161@gmail.com
kshivansh.knp@gmail.com
nandagopalng2004@gmail.com
ashishsoni243k@gmail.com
gaoharimran3@gmail.com
iamrajdeep2005@gmail.com
shaazney123@gmail.com
sumitsahu7017@gmail.com
chiragparashar1812@gmail.com
prathamkoparde@gmail.com
arshiashah1805@gmail.com
sadhuramyk7@gmail.com
surendrayenika@gmail.com
shuklagaurav315@gmail.com
anandreddy.s3215@gmail.com
y.aishwarya999@gmail.com
sujinayak08@gmail.com
utsabdahal34@gmail.com
vsreeragh610@gmail.com
yasharya482190@gmail.com
adithyakashyap007@gmail.com
meet.bakotra.1@gmail.com
Mohd.saif732002@gmail.com
theyash920@gmail.com
muditthakre2004@gmail.com
zairahussain27@gmail.com
vasudeo118@gmail.com
kanthapurva655@gmail.com
arpan.sharma2025@students.sau.ac.in
yeswanthnayani@gmail.com
hadolepranav12@gmail.com
surya23durai@gmail.com
er.madhavmangla@gmail.com
bhushannbagul@gmail.com
jitins532@gmail.com
charank086@gmail.com
jibanchy233@gmail.com
aman.akumar.choudhary@gmail.com
yogesh.chauhan.ai@gmail.com
dsvv.abhi@gmail.com
tusharkukwase24@gmail.com
nandaniprajapati0104@gmail.com
deshmukhaj2005@gmail.com
saranshumrao10@gmail.com
khushbookushwah1620@gmail.com
jaideepkrish23@gmail.com
chandrum0026@gmail.com
mohamedfazil0705@gmail.com
suryanarayanareddypatil@gmail.com
""".split()

remove_prefixes = {e.split('@')[0].strip().lower() for e in to_remove if e.strip()}

# Get all out files > 24 hours
import time
now = time.time()
older_files = []
for f in glob.glob('out/email_*.html'):
    if os.path.getmtime(f) < now - 86400:
        basename = os.path.basename(f)
        prefix = basename[6:-5] # remove email_ and .html
        older_files.append(prefix.lower())

remaining = set(older_files) - remove_prefixes

# Print the ones left
for r in remaining:
    print(r)
print(f"\nTotal remaining: {len(remaining)}")
