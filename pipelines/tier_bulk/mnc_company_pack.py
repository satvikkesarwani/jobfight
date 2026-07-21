"""Curated MNC/large-enterprise expansion for the bulk ATS prober.

The bulk ATS engine probes public board endpoints and safely skips misses. This
pack therefore favours breadth, but keeps the inputs as recognizable company
names instead of hand-written one-off slug guesses.
"""
from __future__ import annotations

import re
from typing import Iterable

from .public_company_universe import PUBLIC_COMPANY_NAMES


MNC_COMPANY_NAMES = [
    # Global banking, payments, insurance, and financial infrastructure.
    "JPMorgan Chase", "Bank of America", "Citigroup", "Wells Fargo",
    "Goldman Sachs", "Morgan Stanley", "BlackRock", "State Street",
    "BNY Mellon", "American Express", "Capital One", "Discover Financial",
    "Fidelity Investments", "Charles Schwab", "Northern Trust",
    "PNC Financial Services", "US Bancorp", "Truist", "RBC",
    "Toronto Dominion Bank", "Scotiabank", "BMO", "CIBC", "HSBC",
    "Barclays", "Standard Chartered", "Lloyds Banking Group", "NatWest",
    "Deutsche Bank", "Commerzbank", "UBS", "Credit Suisse", "BNP Paribas",
    "Societe Generale", "Credit Agricole", "Santander", "BBVA", "ING",
    "ABN AMRO", "UniCredit", "Intesa Sanpaolo", "Nordea", "Danske Bank",
    "DBS Bank", "OCBC", "UOB", "ANZ", "Commonwealth Bank", "Westpac",
    "NAB", "Macquarie", "Nomura", "Mizuho", "SMBC", "MUFG",
    "China Merchants Bank", "Ping An", "AIA", "Prudential", "Manulife",
    "Sun Life", "MetLife", "Aflac", "Allstate", "Travelers",
    "Marsh McLennan", "Aon", "Willis Towers Watson", "Swiss Re",
    "Munich Re", "Zurich Insurance", "AXA", "Allianz", "Chubb",

    # Enterprise software, IT services, cloud, security, and telecom.
    "Microsoft", "Alphabet", "Google", "Amazon", "Amazon Web Services",
    "Apple", "Meta", "Oracle", "SAP", "Adobe", "Salesforce", "ServiceNow",
    "Intuit", "Autodesk", "Workday", "Atlassian", "Zoom", "Dropbox",
    "DocuSign", "Box", "Snowflake", "Datadog", "MongoDB", "Confluent",
    "Elastic", "Splunk", "New Relic", "Dynatrace", "Okta", "CrowdStrike",
    "Palo Alto Networks", "Fortinet", "Check Point", "CyberArk",
    "NortonLifeLock", "Akamai", "Fastly", "Cloudflare", "DigitalOcean",
    "Hewlett Packard Enterprise", "HP Inc", "Dell Technologies",
    "Lenovo", "Cisco Systems", "Juniper Networks", "Arista Networks",
    "NetApp", "Pure Storage", "Seagate", "Western Digital", "IBM",
    "Kyndryl", "DXC Technology", "Cognizant", "Accenture", "Capgemini",
    "EPAM Systems", "Endava", "Globant", "Thoughtworks", "LTIMindtree",
    "Infosys", "TCS", "Wipro", "HCLTech", "Tech Mahindra", "Mphasis",
    "Persistent Systems", "Coforge", "NTT Data", "Fujitsu", "NEC",
    "Orange", "Telefonica", "Vodafone", "BT Group", "Deutsche Telekom",
    "T Mobile", "Verizon", "AT&T", "Comcast", "Charter Communications",
    "Telstra", "Singtel", "Nokia", "Ericsson", "Samsung SDS",

    # Semiconductor, electronics, industrial tech, aerospace, and automotive.
    "Intel", "Nvidia", "AMD", "Qualcomm", "Broadcom", "Texas Instruments",
    "Analog Devices", "Marvell Technology", "NXP Semiconductors",
    "Infineon", "STMicroelectronics", "ON Semiconductor", "Microchip",
    "Renesas", "MediaTek", "TSMC", "UMC", "Samsung Electronics",
    "SK Hynix", "Micron Technology", "ASML", "Applied Materials", "Lam Research",
    "KLA", "Tokyo Electron", "Cadence Design Systems", "Synopsys",
    "Ansys", "Keysight Technologies", "Teradyne", "Advantest", "Arm",
    "Siemens", "Schneider Electric", "ABB", "Honeywell", "Emerson",
    "Rockwell Automation", "Eaton", "Johnson Controls", "Trane Technologies",
    "Carrier", "Otis", "3M", "General Electric", "GE Aerospace",
    "GE Vernova", "RTX", "Raytheon", "Lockheed Martin", "Northrop Grumman",
    "General Dynamics", "L3Harris", "Boeing", "Airbus", "BAE Systems",
    "Thales", "Safran", "Leonardo", "Rolls Royce", "Caterpillar",
    "Deere", "CNH Industrial", "Komatsu", "Hitachi", "Mitsubishi Electric",
    "Toshiba", "Panasonic", "Sony", "Canon", "Ricoh", "Philips",
    "Bosch", "Continental", "ZF Friedrichshafen", "Aptiv", "Magna",
    "Denso", "Toyota", "Honda", "Nissan", "Hyundai", "Kia",
    "Volkswagen", "BMW", "Mercedes Benz", "Stellantis", "Ford",
    "General Motors", "Tesla", "Rivian", "Lucid Motors",

    # Pharma, healthcare, biotech, medtech, and life sciences.
    "UnitedHealth Group", "CVS Health", "Cigna", "Elevance Health",
    "Humana", "Centene", "HCA Healthcare", "Tenet Healthcare",
    "Community Health Systems", "Mayo Clinic", "Cleveland Clinic",
    "Kaiser Permanente", "McKesson", "Cardinal Health", "AmerisourceBergen",
    "Cencora", "Johnson and Johnson", "Pfizer", "Merck", "Bristol Myers Squibb",
    "Eli Lilly", "AbbVie", "Amgen", "Gilead Sciences", "Regeneron",
    "Vertex Pharmaceuticals", "Moderna", "Biogen", "Illumina", "Thermo Fisher",
    "Danaher", "Agilent", "PerkinElmer", "Waters Corporation", "Roche",
    "Novartis", "Sanofi", "GSK", "AstraZeneca", "Bayer", "Boehringer Ingelheim",
    "Novo Nordisk", "Lundbeck", "Fresenius", "Siemens Healthineers",
    "Medtronic", "Stryker", "Boston Scientific", "Edwards Lifesciences",
    "Becton Dickinson", "Zimmer Biomet", "Intuitive Surgical", "ResMed",
    "GE HealthCare", "Philips Healthcare", "Abbott Laboratories",

    # Consumer, retail, media, travel, logistics, and hospitality.
    "Walmart", "Costco", "Target", "Kroger", "Walgreens Boots Alliance",
    "Home Depot", "Lowe's", "Best Buy", "TJX Companies", "Macy's",
    "Nordstrom", "Nike", "Adidas", "Puma", "Lululemon", "VF Corporation",
    "Ralph Lauren", "Levi Strauss", "Gap", "H&M", "Inditex", "Zara",
    "LVMH", "Kering", "Hermes", "Richemont", "Estee Lauder", "L'Oreal",
    "Procter and Gamble", "Unilever", "Nestle", "PepsiCo", "Coca Cola",
    "Mondelez", "Kraft Heinz", "General Mills", "Kellogg", "Kellanova",
    "Conagra", "Tyson Foods", "JBS", "Danone", "Heineken", "Diageo",
    "Anheuser Busch InBev", "Starbucks", "McDonald's", "Yum Brands",
    "Restaurant Brands International", "Domino's Pizza", "Chipotle",
    "Disney", "Netflix", "Warner Bros Discovery", "Paramount", "Comcast NBCUniversal",
    "Sony Pictures", "Universal Music Group", "Spotify", "Electronic Arts",
    "Take Two Interactive", "Roblox", "Booking Holdings", "Expedia Group",
    "Airbnb", "Tripadvisor", "Marriott International", "Hilton", "Hyatt",
    "IHG Hotels", "Accor", "Delta Air Lines", "United Airlines",
    "American Airlines", "Southwest Airlines", "Lufthansa", "Air France KLM",
    "IAG", "Emirates Group", "Qatar Airways", "Singapore Airlines",
    "FedEx", "UPS", "DHL", "Maersk", "CMA CGM", "MSC", "Kuehne Nagel",
    "DSV", "DB Schenker", "CH Robinson", "XPO Logistics",

    # Energy, materials, chemicals, utilities, and infrastructure.
    "ExxonMobil", "Chevron", "Shell", "BP", "TotalEnergies", "Eni",
    "Equinor", "ConocoPhillips", "Phillips 66", "Valero", "Marathon Petroleum",
    "Saudi Aramco", "Petrobras", "Petronas", "Suncor", "Enbridge",
    "TC Energy", "Schlumberger", "Halliburton", "Baker Hughes",
    "NextEra Energy", "Duke Energy", "Southern Company", "Exelon",
    "Dominion Energy", "National Grid", "Iberdrola", "Enel", "Engie",
    "RWE", "E.ON", "Orsted", "Vestas", "Siemens Gamesa", "First Solar",
    "Canadian Solar", "Enphase Energy", "SolarEdge", "BASF", "Dow",
    "DuPont", "LyondellBasell", "SABIC", "Mitsubishi Chemical",
    "Sumitomo Chemical", "Air Liquide", "Linde", "Air Products",
    "PPG Industries", "Sherwin Williams", "AkzoNobel", "Nucor",
    "ArcelorMittal", "Nippon Steel", "POSCO", "Tata Steel", "Rio Tinto",
    "BHP", "Vale", "Glencore", "Anglo American", "Freeport McMoRan",
    "Newmont", "Barrick Gold", "Cemex", "Holcim", "Heidelberg Materials",
    "Saint Gobain", "LafargeHolcim",
]


_LEGAL_SUFFIX_RE = re.compile(
    r"\b(incorporated|corporation|corp|company|co|limited|ltd|plc|group|"
    r"holdings|holding|international|technologies|technology|systems|"
    r"solutions|services|industries|partners|the)\b",
    re.IGNORECASE,
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _words(name: str) -> list[str]:
    clean = name.replace("&", " and ").replace("+", " plus ")
    clean = _LEGAL_SUFFIX_RE.sub(" ", clean)
    return [w for w in _NON_ALNUM_RE.split(clean.lower()) if w]


def slug_variants(name: str) -> set[str]:
    """Generate common ATS board-token variants for a real company name."""
    words = _words(name)
    if not words:
        return set()
    compact = "".join(words)
    hyphen = "-".join(words)
    variants = {compact, hyphen}
    if len(words) > 1:
        variants.add(words[0])
        variants.add("".join(w[0] for w in words if w))
        variants.add(f"{compact}-careers")
        variants.add(f"{hyphen}-careers")
        variants.add(f"{compact}jobs")
        variants.add(f"{hyphen}-jobs")
    return {v for v in variants if len(v) > 1}


def build_mnc_candidates(names: Iterable[str] = (*MNC_COMPANY_NAMES, *PUBLIC_COMPANY_NAMES)) -> list[str]:
    candidates: set[str] = set()
    for name in names:
        candidates.update(slug_variants(name))
    return sorted(candidates)


MNC_ALL_COMPANY_NAMES = sorted({*MNC_COMPANY_NAMES, *PUBLIC_COMPANY_NAMES})
MNC_CANDIDATES = build_mnc_candidates(MNC_ALL_COMPANY_NAMES)
