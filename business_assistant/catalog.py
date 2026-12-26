import json
from importlib.resources import files

from .schemas import Scenario


def all_scenarios():
    return [
        Scenario.model_validate(x)
        for x in json.loads(files("business_assistant.data").joinpath("scenarios.json").read_text(encoding="utf-8"))
    ]


def get_scenario(id):
    for s in all_scenarios():
        if s.id == id:
            return s
    raise ValueError("등록되지 않은 시나리오")
