// Real sources JobFight scrapes — grouped for the two marquee rows.
export const PORTALS_ROW_A = [
  'Internshala', 'Unstop', 'LinkedIn', 'Greenhouse', 'Lever', 'Ashby',
  'Workday', 'RemoteOK', 'Instahyre', 'Cutshort', 'Working Nomads', 'The Hub',
]
export const PORTALS_ROW_B = [
  'Apna', 'SmartRecruiters', 'Adzuna', 'Himalayas', 'Arbeitnow', 'Remotive',
  'The Muse', 'Freshersworld', 'Jobicy', 'WeWorkRemotely', 'Recruitee', 'Workable',
]

export const SOURCE_COUNT = 26
export const COMPANY_PAGES = '2,700+'

// Searchable roles for the early-access form. Each base role also gets an
// "Intern" variant auto-generated below, so the list is 150+ options.
const ROLE_BASE = [
  // Software & Engineering
  'Software Engineer', 'Software Developer', 'SDE', 'Frontend Developer', 'Backend Developer',
  'Full Stack Developer', 'Web Developer', 'Mobile App Developer', 'Android Developer',
  'iOS Developer', 'React Developer', 'Node.js Developer', 'Python Developer', 'Java Developer',
  'C++ Developer', 'Golang Developer', 'PHP Developer', 'Ruby Developer', '.NET Developer',
  'DevOps Engineer', 'Site Reliability Engineer', 'Cloud Engineer', 'Platform Engineer',
  'QA Engineer', 'Test Automation Engineer', 'Security Engineer', 'Blockchain Developer',
  'Game Developer', 'Systems Engineer',
  // Data & AI
  'Data Analyst', 'Data Scientist', 'Data Engineer', 'Analytics Engineer', 'Business Analyst',
  'Business Intelligence Analyst', 'MIS Executive', 'Machine Learning Engineer', 'AI Engineer',
  'AI/ML Engineer', 'GenAI Engineer', 'NLP Engineer', 'Computer Vision Engineer', 'MLOps Engineer',
  'Research Analyst', 'Statistician', 'Quantitative Analyst',
  // Product & Design
  'Product Manager', 'Associate Product Manager', 'Product Analyst', 'Product Designer',
  'UI/UX Designer', 'UX Researcher', 'Graphic Designer', 'Visual Designer', 'Motion Designer',
  'Interaction Designer',
  // Marketing, Growth & Content
  'Digital Marketing', 'Performance Marketing', 'Growth Marketer', 'SEO Specialist',
  'Social Media Manager', 'Content Writer', 'Copywriter', 'Content Strategist', 'Brand Manager',
  'Marketing Analyst',
  // Business, Ops, Sales, HR, Finance
  'Operations Analyst', 'Operations Executive', 'Business Development', 'Sales Executive',
  'Inside Sales', 'Account Manager', 'Customer Success', 'Customer Support', 'HR Generalist',
  'Talent Acquisition', 'Recruiter', 'Finance Analyst', 'Financial Analyst', 'Accountant',
  'Investment Analyst', 'Management Consultant', 'Business Consultant', 'Project Coordinator',
  'Program Manager', 'Supply Chain Analyst', 'Founders Office',
  // Hardware & Core Engineering
  'VLSI Design Engineer', 'Hardware Engineer', 'Electronics Engineer', 'Firmware Engineer',
  'Embedded Systems Engineer', 'IoT Engineer', 'Robotics Engineer', 'Mechanical Engineer',
  'Electrical Engineer', 'Civil Engineer', 'Chemical Engineer', 'Biotech Analyst',
]

// base role + its Intern variant, interleaved so they sit next to each other.
export const ROLE_OPTIONS = ROLE_BASE.flatMap((r) => [r, `${r} Intern`])

export const STEPS = [
  { n: '01', title: 'We scan everywhere', body: '26 job boards + 2,700+ company career pages, swept every single day.' },
  { n: '02', title: 'We filter for freshers', body: 'Only genuine internships & 0–1 year roles. No senior listings, no stale posts, no login walls.' },
  { n: '03', title: 'You get matched', body: 'Tell us your role & location once. We email you the best new matches, ranked — straight to your inbox.' },
]

export const TESTIMONIALS = [
  {
    name: 'Neha Barge', role: 'Data Analyst · Pune', initial: 'N', color: '#FF5A3C',
    quote: 'Got 20 hand-picked Data Analyst roles across Bengaluru, Pune and remote — all with direct apply links. Saved me hours of scrolling.',
  },
  {
    name: 'Rahul Dubey', role: 'B.Tech CS · Ahmedabad', initial: 'R', color: '#2A7DE1',
    quote: 'They matched my Python + SQL + Power BI stack perfectly. Wipro, Amazon, EXL — all in one email, none of them stale.',
  },
  {
    name: 'Himanshi Sharma', role: 'AI/ML Intern · Remote', initial: 'H', color: '#12B981',
    quote: 'I said "0–1 year only" and they actually listened — a whole list of genuine AI/ML internships, zero roles asking for 3 years.',
  },
  {
    name: 'Samiksha', role: 'SDE Intern · Bengaluru', initial: 'S', color: '#8B5CF6',
    quote: 'Second-year student here. Every role they sent was a real internship, not a full-time posting in disguise. Exactly what I needed.',
  },
  {
    name: 'Manav N.', role: 'Business Analyst · Delhi', initial: 'M', color: '#F59E0B',
    quote: 'Internships prioritised, remote jobs included, and roles from four different portals in a single mail. Felt genuinely personalised.',
  },
]
