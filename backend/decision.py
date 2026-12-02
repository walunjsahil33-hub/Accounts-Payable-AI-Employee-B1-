
def decide(rule_results):
    reasons = []

    has_reject = False
    has_flag = False

    for rule in rule_results:
        if not rule["passed"]:
            reasons.append(rule["message"])

            if rule["severity"] == "REJECT":
                has_reject = True
            elif rule["severity"] == "FLAG":
                has_flag = True

    if has_reject:
        decision = "REJECT"
    elif has_flag:
        decision = "FLAG"
    else:
        decision = "AUTO_APPROVE"

    return {
        "decision": decision,
        "reasons": reasons,
        "rule_results": rule_results
    }
