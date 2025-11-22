# FAIRDIV REST API

A production-ready, containerized REST API for computing fair divisions of assets between parties.

## Overview

FAIRDIV implements sophisticated fair division algorithms to allocate assets (both divisible and indivisible) between multiple parties while optimizing for:

- **Envy-freeness**: No party prefers another party's allocation to their own
- **Proportionality**: Each party receives at least their fair share (1/n of total value)
- **Utilitarian efficiency**: Maximizing total welfare across all parties

The API supports monetary compensation to achieve fairness when perfect allocation is impossible with indivisible goods alone.

## Features

- ✅ **Multiple preference modes**: Star ratings (1-5) or point allocation
- ✅ **Flexible asset types**: Handles both divisible and indivisible assets
- ✅ **Cash compensation**: Optional monetary transfers to restore fairness
- ✅ **Comprehensive metrics**: Detailed fairness and efficiency analysis
- ✅ **Production-ready**: Fully containerized with Docker
- ✅ **Well-documented API**: Auto-generated OpenAPI/Swagger docs
- ✅ **Strongly typed**: Pydantic models with validation
- ✅ **Tested**: Comprehensive test suite included

## Quick Start

### Using Docker (Recommended)

1. **Build the Docker image:**

```bash
docker build -t fairdiv-api .
```

2. **Run the container:**

```bash
docker run -p 8000:8000 fairdiv-api
```

3. **Access the API:**

- API: http://localhost:8000
- Interactive docs: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### Local Development

1. **Install dependencies:**

```bash
pip install -r requirements.txt
```

2. **Run the server:**

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

3. **Run tests:**

```bash
pytest tests/ -v
```

## API Endpoints

### `POST /allocate`

Compute a fair allocation of assets between parties.

**Request Body:**

```json
{
  "config": {
    "preference_mode": "stars",
    "allow_cash_compensation": true,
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
        "A2": 3,
        "A3": 1
      }
    },
    {
      "id": "P2",
      "name": "Bob",
      "preferences": {
        "A1": 2,
        "A2": 5,
        "A3": 4
      }
    }
  ],
  "assets": [
    {
      "id": "A1",
      "name": "Family Home",
      "economic_value": 400000,
      "divisible": false
    },
    {
      "id": "A2",
      "name": "Investment Portfolio",
      "economic_value": 200000,
      "divisible": true
    },
    {
      "id": "A3",
      "name": "Car",
      "economic_value": 30000,
      "divisible": false
    }
  ]
}
```

**Response:**

```json
{
  "success": true,
  "allocation": [
    {
      "asset_id": "A1",
      "asset_name": "Family Home",
      "allocations": {
        "P1": 1.0
      },
      "economic_value": 400000
    },
    {
      "asset_id": "A2",
      "asset_name": "Investment Portfolio",
      "allocations": {
        "P1": 0.4,
        "P2": 0.6
      },
      "economic_value": 200000
    },
    {
      "asset_id": "A3",
      "asset_name": "Car",
      "allocations": {
        "P2": 1.0
      },
      "economic_value": 30000
    }
  ],
  "party_bundles": [
    {
      "party_id": "P1",
      "party_name": "Alice",
      "assets_received": {
        "A1": 1.0,
        "A2": 0.4
      },
      "total_economic_value": 480000,
      "total_utility": 0.64,
      "cash_transfer": -165000,
      "final_value": 315000
    },
    {
      "party_id": "P2",
      "party_name": "Bob",
      "assets_received": {
        "A2": 0.6,
        "A3": 1.0
      },
      "total_economic_value": 150000,
      "total_utility": 0.68,
      "cash_transfer": 165000,
      "final_value": 315000
    }
  ],
  "fairness_metrics": {
    "is_envy_free": true,
    "is_proportional": true,
    "total_utility": 1.32,
    "max_envy": 0.0,
    "envy_pairs": [],
    "proportionality_ratios": {
      "P1": 1.05,
      "P2": 1.02
    },
    "nash_welfare": 0.66
  },
  "total_cash_transfers": 330000,
  "diagnostics": {
    "algorithm_version": "1.0.0",
    "n_parties": 2,
    "n_assets": 3,
    "n_indivisible": 2,
    "n_divisible": 1,
    "preference_mode": "stars",
    "total_economic_value": 630000,
    "cash_compensation_used": true
  },
  "warnings": []
}
```

### `GET /health`

Health check endpoint.

**Response:**

```json
{
  "status": "healthy",
  "service": "FAIRDIV REST API",
  "version": "1.0.0"
}
```

### `GET /`

Root endpoint with service information and available endpoints.

## Configuration Options

### Preference Modes

- **`stars`**: Rate assets on a 1-5 scale (1 = low preference, 5 = high preference)
- **`points`**: Allocate a budget of points across assets (e.g., 100 points total)

### Cash Compensation

- **`allow_cash_compensation`**: Enable/disable monetary transfers
- **`cash_source`**:
  - `"existing_assets"`: Cash comes from liquidating divisible assets
  - `"external"`: Cash comes from outside the asset pool
- **`max_net_transfer_per_party`**: Limit on cash transfers per party (optional)

### Fairness Priorities

Order of importance for fairness criteria:

1. `"envy_free"`: Minimize envy between parties
2. `"proportional"`: Ensure each party gets ≥ 1/n share
3. `"utilitarian"`: Maximize total utility

### Tie Breaking

- `"random"`: Random selection
- `"lexicographic"`: Based on party/asset ordering
- `"minimize_cash_transfers"`: Prefer allocations requiring less cash

## Use Cases

### Divorce Asset Division

Fairly divide marital assets (house, cars, investments) between spouses based on their preferences.

### Estate Distribution

Allocate inherited assets among heirs while respecting wishes and fairness.

### Business Partnership Dissolution

Divide business assets and intellectual property when partners part ways.

### Roommate Asset Split

Fair division of shared purchases when roommates move out.

## Algorithm Details

The FAIRDIV engine implements:

1. **Utility Matrix Construction**: Normalizes preferences to [0, 1] scale
2. **Indivisible Asset Allocation**:
   - Brute force enumeration for small problems (≤10 assets, ≤4 parties)
   - Greedy heuristic with fairness optimization for larger problems
3. **Divisible Asset Allocation**: Proportional splitting to balance utilities
4. **Cash Compensation**: Computed to equalize economic values
5. **Fairness Metrics**: Comprehensive analysis of envy, proportionality, and welfare

### Fairness Guarantees

- **Envy-freeness**: Aims for EF (envy-free) or EF1 (envy-free up to one good)
- **Proportionality**: Each party receives ≥ 1/n of total value by their valuation
- **Pareto efficiency**: No reallocation can make someone better off without hurting others

## Examples

### Example 1: Simple Two-Party Division with Stars

```bash
curl -X POST http://localhost:8000/allocate \
  -H "Content-Type: application/json" \
  -d '{
    "config": {
      "preference_mode": "stars",
      "allow_cash_compensation": true
    },
    "parties": [
      {
        "id": "P1",
        "name": "Alice",
        "preferences": {"House": 5, "Car": 3}
      },
      {
        "id": "P2",
        "name": "Bob",
        "preferences": {"House": 2, "Car": 5}
      }
    ],
    "assets": [
      {
        "id": "House",
        "name": "Family Home",
        "economic_value": 400000,
        "divisible": false
      },
      {
        "id": "Car",
        "name": "Vehicle",
        "economic_value": 30000,
        "divisible": false
      }
    ]
  }'
```

### Example 2: Three-Party with Point Allocation

```bash
curl -X POST http://localhost:8000/allocate \
  -H "Content-Type: application/json" \
  -d '{
    "config": {
      "preference_mode": "points",
      "total_points_budget": 100,
      "allow_cash_compensation": true
    },
    "parties": [
      {
        "id": "P1",
        "name": "Alice",
        "preferences": {"A1": 50, "A2": 30, "A3": 20}
      },
      {
        "id": "P2",
        "name": "Bob",
        "preferences": {"A1": 20, "A2": 60, "A3": 20}
      },
      {
        "id": "P3",
        "name": "Carol",
        "preferences": {"A1": 30, "A2": 10, "A3": 60}
      }
    ],
    "assets": [
      {
        "id": "A1",
        "name": "Real Estate",
        "economic_value": 500000,
        "divisible": false
      },
      {
        "id": "A2",
        "name": "Investments",
        "economic_value": 300000,
        "divisible": true
      },
      {
        "id": "A3",
        "name": "Collectibles",
        "economic_value": 100000,
        "divisible": false
      }
    ]
  }'
```

## Testing

Run the test suite:

```bash
# Run all tests
pytest tests/ -v

# Run specific test
pytest tests/test_api.py::test_simple_allocation_stars -v

# Run with coverage
pytest tests/ --cov=app --cov-report=html
```

## Project Structure

```
INTERFACCIA1/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application & endpoints
│   ├── models.py            # Pydantic schemas
│   └── core/
│       ├── __init__.py
│       └── fairdiv.py       # Fair division algorithm
├── tests/
│   ├── __init__.py
│   └── test_api.py          # API tests
├── Dockerfile               # Container build file
├── requirements.txt         # Python dependencies
├── .dockerignore
└── README.md
```

## Performance

- **Small problems** (≤10 indivisible assets, ≤4 parties): Optimal allocation via enumeration
- **Larger problems**: Fast greedy heuristic with fairness guarantees
- **Response time**: Typically < 100ms for most problems
- **Memory**: Minimal footprint, scales linearly with problem size

## Security

- Non-root user in Docker container
- Input validation via Pydantic
- CORS middleware configurable
- Health checks enabled
- No external dependencies at runtime

## License

This project is provided as-is for educational and production use.

## Support

For issues, questions, or contributions, please open an issue in the repository.

## Version

Current version: **1.0.0**

Built with:
- Python 3.11
- FastAPI 0.109.0
- NumPy 1.26.3
- Pydantic 2.5.3
