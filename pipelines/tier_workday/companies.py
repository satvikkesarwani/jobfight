"""Verified Workday career API endpoints.

Workday URLs need both a host and a site token. Speculative hosts often return
422, so this list intentionally contains endpoints that were already verified by
the existing standalone Workday tools.
"""
from __future__ import annotations

from typing import NamedTuple


class WorkdayEndpoint(NamedTuple):
    label: str
    host: str
    site: str


ENDPOINTS: tuple[WorkdayEndpoint, ...] = (
    WorkdayEndpoint("intel", "intel.wd1.myworkdayjobs.com", "External"),
    WorkdayEndpoint("nvidia", "nvidia.wd5.myworkdayjobs.com", "NVIDIAExternalCareerSite"),
    WorkdayEndpoint("micron", "micron.wd1.myworkdayjobs.com", "External"),
    WorkdayEndpoint("analog-devices", "analogdevices.wd1.myworkdayjobs.com", "External"),
    WorkdayEndpoint("marvell", "marvell.wd1.myworkdayjobs.com", "MarvellCareers"),
    WorkdayEndpoint("globalfoundries", "globalfoundries.wd1.myworkdayjobs.com", "External"),
    WorkdayEndpoint("applied-materials", "amat.wd1.myworkdayjobs.com", "External"),
    WorkdayEndpoint("nxp", "nxp.wd3.myworkdayjobs.com", "careers"),
)

