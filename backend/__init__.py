def calculate_priority(
    severity,
    victim_count,
    urgency,
    vulnerability,
    waiting_time,
    medical_risk=3
):
    severity_score = (severity / 5) * 30

    victim_score = min(victim_count / 100, 1) * 20

    urgency_score = (urgency / 5) * 20

    medical_score = (medical_risk / 5) * 15

    vulnerability_score = (vulnerability / 5) * 10

    waiting_score = min(waiting_time / 60, 1) * 5

    score = (
        severity_score
        + victim_score
        + urgency_score
        + medical_score
        + vulnerability_score
        + waiting_score
    )

    score = round(min(score, 100), 2)

    if score >= 80:
        classification = "Critical"
    elif score >= 60:
        classification = "High"
    elif score >= 40:
        classification = "Medium"
    else:
        classification = "Low"

    return score, classification