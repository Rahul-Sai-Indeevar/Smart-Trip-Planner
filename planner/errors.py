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

    @property
    def headers(self) -> dict[str, str] | None:
        return None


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


class PlanningUnavailableError(PlanningError):
    status_code = 422
    code = "PLANNING_UNAVAILABLE"

    def __init__(
        self,
        city: str,
        coverage_level: str,
        suggestions: list[dict] | None = None,
    ):
        self.city = city
        self.coverage_level = coverage_level
        self.suggestions = suggestions or []
        if self.suggestions:
            names = ", ".join(str(item["name"]) for item in self.suggestions[:3])
            alternative = f" Try a plan-ready destination such as {names}."
        else:
            alternative = " Choose another plan-ready destination to build a route."
        super().__init__(
            f"{city} has an overview-only ({coverage_level}) catalogue profile, "
            "so verified stay, activity and route estimates are not available yet."
            f"{alternative} You can still browse {city} for highlights and photos."
        )

    def to_payload(self) -> dict:
        return {
            **super().to_payload(),
            "city": self.city,
            "coverage_level": self.coverage_level,
            "suggested_destinations": self.suggestions,
        }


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


class OptionNotFoundError(PlanningError):
    status_code = 404
    code = "OPTION_NOT_FOUND"

    def __init__(self, option_id: str):
        self.option_id = option_id
        super().__init__("That route option is not part of the calculated plan.")


class AuthenticationError(PlanningError):
    status_code = 401
    code = "AUTH_REQUIRED"

    def __init__(self, message: str = "Sign in to use AI features."):
        super().__init__(message)

    @property
    def headers(self) -> dict[str, str]:
        return {"WWW-Authenticate": "Bearer"}


class AuthUnavailableError(PlanningError):
    status_code = 503
    code = "AUTH_UNAVAILABLE"


class AIRateLimitedError(PlanningError):
    status_code = 429
    code = "AI_RATE_LIMITED"

    def __init__(self, retry_after_seconds: int):
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__(
            f"Too many AI requests. Please try again in {self.retry_after_seconds} seconds."
        )

    def to_payload(self) -> dict:
        return {
            **super().to_payload(),
            "retry_after_seconds": self.retry_after_seconds,
        }

    @property
    def headers(self) -> dict[str, str]:
        return {"Retry-After": str(self.retry_after_seconds)}
