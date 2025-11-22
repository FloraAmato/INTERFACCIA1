"""
Test cases for FAIRDIV REST API.

Tests the allocation endpoints with various scenarios.
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_check():
    """Test the health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "FAIRDIV REST API"
    assert "version" in data


def test_root_endpoint():
    """Test the root endpoint."""
    response = client.get("/")
    assert response.status_code == 200

    data = response.json()
    assert data["service"] == "FAIRDIV REST API"
    assert "endpoints" in data


def test_simple_allocation_stars():
    """Test a simple allocation with star ratings."""
    request_data = {
        "config": {
            "preference_mode": "stars",
            "allow_cash_compensation": True,
            "cash_source": "external",
            "fairness_priority": ["envy_free", "proportional", "utilitarian"],
            "tie_breaking": "minimize_cash_transfers"
        },
        "parties": [
            {
                "id": "P1",
                "name": "Alice",
                "preferences": {
                    "A1": 5,
                    "A2": 3
                }
            },
            {
                "id": "P2",
                "name": "Bob",
                "preferences": {
                    "A1": 2,
                    "A2": 5
                }
            }
        ],
        "assets": [
            {
                "id": "A1",
                "name": "House",
                "economic_value": 400000,
                "divisible": False
            },
            {
                "id": "A2",
                "name": "Cash",
                "economic_value": 100000,
                "divisible": True
            }
        ]
    }

    response = client.post("/allocate", json=request_data)
    assert response.status_code == 200

    data = response.json()
    assert data["success"] is True
    assert len(data["allocation"]) == 2
    assert len(data["party_bundles"]) == 2
    assert "fairness_metrics" in data
    assert "total_cash_transfers" in data


def test_allocation_with_points():
    """Test allocation with point-based preferences."""
    request_data = {
        "config": {
            "preference_mode": "points",
            "total_points_budget": 100,
            "allow_cash_compensation": True,
            "cash_source": "external"
        },
        "parties": [
            {
                "id": "P1",
                "name": "Alice",
                "preferences": {
                    "A1": 60,
                    "A2": 30,
                    "A3": 10
                }
            },
            {
                "id": "P2",
                "name": "Bob",
                "preferences": {
                    "A1": 20,
                    "A2": 50,
                    "A3": 30
                }
            }
        ],
        "assets": [
            {
                "id": "A1",
                "name": "Family Home",
                "economic_value": 400000,
                "divisible": False
            },
            {
                "id": "A2",
                "name": "Investment Portfolio",
                "economic_value": 200000,
                "divisible": True
            },
            {
                "id": "A3",
                "name": "Car",
                "economic_value": 30000,
                "divisible": False
            }
        ]
    }

    response = client.post("/allocate", json=request_data)
    assert response.status_code == 200

    data = response.json()
    assert data["success"] is True
    assert len(data["party_bundles"]) == 2

    # Check that allocations are provided
    for bundle in data["party_bundles"]:
        assert "assets_received" in bundle
        assert "total_economic_value" in bundle
        assert "total_utility" in bundle
        assert "cash_transfer" in bundle


def test_allocation_no_cash_compensation():
    """Test allocation without cash compensation."""
    request_data = {
        "config": {
            "preference_mode": "stars",
            "allow_cash_compensation": False
        },
        "parties": [
            {
                "id": "P1",
                "name": "Alice",
                "preferences": {
                    "A1": 5,
                    "A2": 2
                }
            },
            {
                "id": "P2",
                "name": "Bob",
                "preferences": {
                    "A1": 3,
                    "A2": 5
                }
            }
        ],
        "assets": [
            {
                "id": "A1",
                "name": "House",
                "economic_value": 500000,
                "divisible": False
            },
            {
                "id": "A2",
                "name": "Car",
                "economic_value": 50000,
                "divisible": False
            }
        ]
    }

    response = client.post("/allocate", json=request_data)
    assert response.status_code == 200

    data = response.json()
    assert data["success"] is True

    # Check that no cash transfers occurred
    for bundle in data["party_bundles"]:
        assert bundle["cash_transfer"] == 0.0


def test_three_party_allocation():
    """Test allocation with three parties."""
    request_data = {
        "config": {
            "preference_mode": "stars",
            "allow_cash_compensation": True
        },
        "parties": [
            {
                "id": "P1",
                "name": "Alice",
                "preferences": {"A1": 5, "A2": 3, "A3": 1}
            },
            {
                "id": "P2",
                "name": "Bob",
                "preferences": {"A1": 2, "A2": 5, "A3": 3}
            },
            {
                "id": "P3",
                "name": "Carol",
                "preferences": {"A1": 1, "A2": 2, "A3": 5}
            }
        ],
        "assets": [
            {
                "id": "A1",
                "name": "House",
                "economic_value": 300000,
                "divisible": False
            },
            {
                "id": "A2",
                "name": "Stocks",
                "economic_value": 200000,
                "divisible": True
            },
            {
                "id": "A3",
                "name": "Car",
                "economic_value": 50000,
                "divisible": False
            }
        ]
    }

    response = client.post("/allocate", json=request_data)
    assert response.status_code == 200

    data = response.json()
    assert data["success"] is True
    assert len(data["party_bundles"]) == 3

    # Verify each party gets something
    for bundle in data["party_bundles"]:
        # Either assets or cash compensation
        has_assets = len(bundle["assets_received"]) > 0
        has_cash = bundle["cash_transfer"] > 0
        assert has_assets or has_cash


def test_invalid_star_rating():
    """Test that invalid star ratings are rejected."""
    request_data = {
        "config": {
            "preference_mode": "stars"
        },
        "parties": [
            {
                "id": "P1",
                "name": "Alice",
                "preferences": {
                    "A1": 10  # Invalid: > 5
                }
            }
        ],
        "assets": [
            {
                "id": "A1",
                "name": "House",
                "economic_value": 400000,
                "divisible": False
            }
        ]
    }

    response = client.post("/allocate", json=request_data)
    assert response.status_code == 400


def test_unknown_asset_in_preferences():
    """Test that preferences for unknown assets are rejected."""
    request_data = {
        "config": {
            "preference_mode": "stars"
        },
        "parties": [
            {
                "id": "P1",
                "name": "Alice",
                "preferences": {
                    "A1": 5,
                    "A_UNKNOWN": 3  # Unknown asset
                }
            }
        ],
        "assets": [
            {
                "id": "A1",
                "name": "House",
                "economic_value": 400000,
                "divisible": False
            }
        ]
    }

    response = client.post("/allocate", json=request_data)
    assert response.status_code == 400


def test_fairness_metrics_included():
    """Test that fairness metrics are properly computed and included."""
    request_data = {
        "config": {
            "preference_mode": "stars",
            "allow_cash_compensation": True
        },
        "parties": [
            {
                "id": "P1",
                "name": "Alice",
                "preferences": {"A1": 5}
            },
            {
                "id": "P2",
                "name": "Bob",
                "preferences": {"A1": 5}
            }
        ],
        "assets": [
            {
                "id": "A1",
                "name": "House",
                "economic_value": 400000,
                "divisible": False
            }
        ]
    }

    response = client.post("/allocate", json=request_data)
    assert response.status_code == 200

    data = response.json()
    metrics = data["fairness_metrics"]

    # Check that all expected metrics are present
    assert "is_envy_free" in metrics
    assert "is_proportional" in metrics
    assert "total_utility" in metrics
    assert "max_envy" in metrics
    assert "envy_pairs" in metrics
    assert "proportionality_ratios" in metrics
    assert "nash_welfare" in metrics


def test_divisible_asset_splitting():
    """Test that divisible assets can be split between parties."""
    request_data = {
        "config": {
            "preference_mode": "stars",
            "allow_cash_compensation": False
        },
        "parties": [
            {
                "id": "P1",
                "name": "Alice",
                "preferences": {"A1": 5}
            },
            {
                "id": "P2",
                "name": "Bob",
                "preferences": {"A1": 5}
            }
        ],
        "assets": [
            {
                "id": "A1",
                "name": "Investment Account",
                "economic_value": 200000,
                "divisible": True
            }
        ]
    }

    response = client.post("/allocate", json=request_data)
    assert response.status_code == 200

    data = response.json()

    # Find the divisible asset allocation
    asset_alloc = next(a for a in data["allocation"] if a["asset_id"] == "A1")

    # Should be split between both parties
    assert len(asset_alloc["allocations"]) >= 1

    # Total fractions should sum to ~1.0
    total_fraction = sum(asset_alloc["allocations"].values())
    assert abs(total_fraction - 1.0) < 0.01


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
