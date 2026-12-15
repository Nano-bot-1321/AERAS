
def calculate_priority(
    severity=3,
    victim_count=1,
    urgency=3,
    vulnerability=0,
    waiting_time=0,
    medical_risk=3
):
    """
    Calculate emergency priority score.
    Returns:
        priority_score: Integer between 0 and 100
        classification: Critical / High / Medium / Low
    """

    # Normalize inputs
    severity = max(1, min(5, int(severity)))
    urgency = max(1, min(5, int(urgency)))
    medical_risk = max(1, min(5, int(medical_risk)))
    victim_count = max(0, int(victim_count))
    waiting_time = max(0, int(waiting_time))

    # Convert vulnerability into a numeric value
    if isinstance(vulnerability, bool):
        vulnerability = 5 if vulnerability else 0
    else:
        vulnerability = max(0, min(5, int(vulnerability)))

    # Priority calculation
    score = (
        severity * 10
        + urgency * 5
        + medical_risk * 5
        + min(victim_count, 20)
        + vulnerability * 2
        + min(waiting_time, 10)
    )

    # Normalize score to 100
    priority_score = min(100, max(0, score))

    # Emergency classification
    if priority_score >= 80:
        classification = "Critical"
    elif priority_score >= 60:
        classification = "High"
    elif priority_score >= 40:
        classification = "Medium"
    else:
        classification = "Low"

    return priority_score, classification
