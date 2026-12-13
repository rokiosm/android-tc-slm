"""Shared confidence and abstention policy for training and evaluation."""
from copy import deepcopy
import math
import re

THRESHOLD = 0.60
UNVERIFIED = "필요한 화면 정보가 보이지 않아 판단을 보류한다."

def probability(value):
    return (type(value) in (int, float) and math.isfinite(value)
            and 0 <= value <= 1)


def decision_status(answer, criteria):
    if not isinstance(answer, dict):
        return 'INVALID_RESPONSE'
    scores = answer.get('probabilities')
    choice = answer.get('choice')
    confidence = answer.get('confidence')
    if (not isinstance(scores, dict) or set(scores) != set(criteria)
            or not isinstance(choice, str) or choice not in criteria
            or not probability(confidence)
            or not all(probability(v) for v in scores.values())
            or abs(sum(scores.values()) - 1) > 1e-5
            or scores[choice] + 1e-8 < max(scores.values())
            or not probability(answer.get('unknown_probability', 0))):
        return 'INVALID_RESPONSE'
    if (choice == 'UNKNOWN' or answer.get('abstain', False) is not False
            or answer.get('abstained', False) is not False
            or answer.get('unknown_probability', 0) >= .5):
        return 'ABSTAINED'
    return 'ACCEPTED' if confidence > THRESHOLD else 'LOW_CONFIDENCE'


def decision_request(request, explicit_unknown):
    payload = deepcopy(request)
    field, question = next(iter(payload["questions"].items()))
    if explicit_unknown:
        question["criteria"]["UNVERIFIED"] = UNVERIFIED
    return payload, field, question["criteria"]


def localized_decision_request(request, explicit_unknown):
    payload, field, criteria = decision_request(request, explicit_unknown)
    if explicit_unknown and not re.search("[가-힣]", request["questions"][field]["instructions"]):
        criteria["UNVERIFIED"] = (
            "Withhold judgment because the necessary evidence is unavailable or insufficient."
        )
    return payload, field, criteria
