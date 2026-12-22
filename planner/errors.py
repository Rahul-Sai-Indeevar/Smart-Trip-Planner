"""Domain errors mapped to HTTP responses by the API layer."""

from __future__ import annotations


class PlanningError(Exception):
    status_code = 422
    code = "PLANNING_ERROR"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    def to_payload(self) -> dict:
        return {"detail": self.message, "code": self.code}


class CityNotFoundError(PlanningError):
    status_code = 404
    code = "CITY_NOT_FOUND"

    def __init__(self, cities: list[str]):
        self.cities = cities
        label = "cities" if len(cities) != 1 else "city"
        super().__init__(f"Unknown {label}: {', '.join(cities)}.")

    def to_payload(self) -> dict:
        return {**super().to_payload(), "unknown_cities": self.cities}


class MissingPlanningDataError(PlanningError):
    status_code = 422
    code = "DATA_INCOMPLETE"

    def __init__(self, city: str, field: str):
        self.city = city
        self.field = field
        super().__init__(f"Missing {field} data for {city}. Unable to build a complete plan.")

    def to_payload(self) -> dict:
        return {**super().to_payload(), "missing": {"city": self.city, "field": self.field}}


class NoRouteError(PlanningError):
    status_code = 404
    code = "NO_ROUTE"

    def __init__(self, source: str, destinations: list[str], modes: list[str]):
        self.source = source
        self.destinations = destinations
        self.modes = modes
        mode_text = ", ".join(modes) if modes else "any"
        super().__init__(
            f"No route connects {source} and {', '.join(destinations)} "
            f"using the allowed modes ({mode_text})."
        )

    def to_payload(self) -> dict:
        return {
            **super().to_payload(),
            "source": self.source,
            "destinations": self.destinations,
            "modes": self.modes,
        }


class BudgetInfeasibleError(PlanningError):
    status_code = 422
    code = "BUDGET_TOO_LOW"

    def __init__(self, minimum_budget: int, requested_budget: int):
        self.minimum_budget = minimum_budget
        self.requested_budget = requested_budget
        super().__init__(
            f"Budget Rs {requested_budget} is below the minimum required "
            f"Rs {minimum_budget} for this trip."
        )

    def to_payload(self) -> dict:
        return {
            **super().to_payload(),
            "minimum_budget": self.minimum_budget,
            "requested_budget": self.requested_budget,
        }
