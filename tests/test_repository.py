from planner.domain import TransportMode
from planner.repository import PostgresPlanningRepository, build_planning_data


def test_build_planning_data_from_relational_rows():
    locations = [
        {
            "name": "Hyderabad",
            "lat": 17.385,
            "lon": 78.486,
            "avg_food_cost_per_day": 800,
        },
        {
            "name": "Chennai",
            "lat": 13.082,
            "lon": 80.270,
            "avg_food_cost_per_day": 700,
        },
    ]
    hotels = [
        {"city": "Chennai", "name": "Budget Stay", "type": "Budget", "cost_per_night": 900},
        {"city": "Chennai", "name": "Missing Cost", "type": "Luxury", "cost_per_night": None},
        {"city": "Unknown", "name": "Orphan Hotel", "type": None, "cost_per_night": 100},
    ]
    activities = [
        {
            "city": "Chennai",
            "name": "Beach Walk",
            "cost": 0,
            "tags": ["relaxation"],
            "duration_hours": 2,
        },
        {
            "city": "Chennai",
            "name": "Generic Tour",
            "cost": 500,
            "tags": None,
            "duration_hours": None,
        },
    ]
    routes = [
        {
            "from_city": "Hyderabad",
            "to_city": "Chennai",
            "mode": "TRAIN",
            "cost": 1200,
            "time_mins": 840,
        },
        {
            "from_city": "Chennai",
            "to_city": "Hyderabad",
            "mode": "flight",
            "cost": 4500,
            "time_mins": 90,
        },
        {
            "from_city": "Hyderabad",
            "to_city": "Chennai",
            "mode": "SPACESHIP",
            "cost": 1,
            "time_mins": 1,
        },
        {
            "from_city": "Chennai",
            "to_city": "Atlantis",
            "mode": "BUS",
            "cost": 100,
            "time_mins": 120,
        },
        {
            "from_city": "Chennai",
            "to_city": "Hyderabad",
            "mode": "BUS",
            "cost": -1,
            "time_mins": 120,
        },
    ]

    data = build_planning_data(locations, hotels, activities, routes)

    assert set(data.locations) == {"Hyderabad", "Chennai"}
    chennai = data.locations["Chennai"]
    assert chennai.avg_food_cost_per_day == 700
    assert [hotel.name for hotel in chennai.hotels] == ["Budget Stay", "Missing Cost"]
    assert chennai.hotels[1].cost_per_night is None
    assert chennai.activities[0].tags == ("relaxation",)
    assert chennai.activities[1].tags == ()

    outbound = data.adjacency["Hyderabad"]
    assert len(outbound) == 1
    assert outbound[0].to == "Chennai"
    assert outbound[0].mode == TransportMode.TRAIN
    inbound = data.adjacency["Chennai"]
    assert len(inbound) == 1
    assert inbound[0].mode == TransportMode.FLIGHT


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _FakeConnection:
    def __init__(self, row):
        self._row = row
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def execute(self, query, params=None):
        self.calls.append((query, params))
        return _FakeResult(self._row)


def test_location_description_uses_parameterized_query(monkeypatch):
    repository = PostgresPlanningRepository("postgresql://example")
    connection = _FakeConnection({"description": "A coastal city."})
    monkeypatch.setattr(repository, "_connect", lambda: connection)

    description = repository.get_location_description("Chennai")

    assert description == "A coastal city."
    assert connection.calls[0][1] == ("Chennai",)
    assert "description" in connection.calls[0][0]


def test_missing_location_description_returns_none(monkeypatch):
    repository = PostgresPlanningRepository("postgresql://example")
    connection = _FakeConnection(None)
    monkeypatch.setattr(repository, "_connect", lambda: connection)

    assert repository.get_location_description("Unknown") is None
