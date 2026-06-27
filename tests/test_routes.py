import pytest


@pytest.mark.parametrize(
    ("path", "title"),
    [
        ("/", "Dashboard"),
        ("/raw-data-processing", "Raw Data Processing"),
        ("/upload-history", "Upload History"),
        ("/filter-data", "Filter Data"),
        ("/settings", "Settings"),
    ],
)
def test_nav_pages_are_routable(client, path, title):
    response = client.get(path)
    assert response.status_code == 200
    assert title.encode() in response.data


def test_supporting_blueprints_are_registered(client):
    assert client.get("/uploads/health").json["status"] == "ready"
    assert client.get("/mapping/health").json["status"] == "ready"
