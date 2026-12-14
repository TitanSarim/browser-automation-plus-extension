"""Hard policy documents always injected into the policies collection."""

POLICY_DOCS: list[tuple[str, str]] = [
    (
        "policy_truthfulness",
        "Never invent employers, job titles, degrees, certifications, or achievements. "
        "Only use facts present in the candidate profile, CVs, or answer bank. "
        "If unknown, say the information is not available and leave the field blank or mark needs_review.",
    ),
    (
        "policy_patience",
        "Recruiter outreach patience limits: do not exceed max messages per recruiter, "
        "respect min days between messages, respect daily connect and apply caps. "
        "Never chase a recruiter who has not replied. One intro after connection accept; "
        "at most one follow-up if rules allow.",
    ),
    (
        "policy_dry_run",
        "When JOBS_DRY_RUN is true, the Chrome extension must not click final Submit on "
        "applications and must not send live connection notes or messages. Simulate only.",
    ),
    (
        "policy_safety",
        "Never bypass captchas, login walls, phone verification, or access controls. "
        "Stop and report needs_review. Do not use Playwright, Selenium, or webdriver.",
    ),
    (
        "policy_browser",
        "Browser control is exclusively via Chrome extension content scripts that read "
        "and act on the real DOM of the user's logged-in LinkedIn or Indeed tab.",
    ),
]
