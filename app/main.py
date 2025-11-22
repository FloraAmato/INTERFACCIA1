"""
FAIRDIV REST API - Main application.

FastAPI application providing fair division allocation services.
"""

import logging
from typing import Dict, Any
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.models import (
    AllocationRequest,
    AllocationResponse,
    HealthResponse,
    AssetAllocation,
    PartyBundle,
    FairnessMetrics
)
from app.core.fairdiv import FairDivisionEngine
from app import __version__

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="FAIRDIV REST API",
    description="Fair division allocation service for distributing assets between parties",
    version=__version__,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify allowed origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event():
    """Initialize application on startup."""
    logger.info(f"Starting FAIRDIV REST API v{__version__}")
    logger.info("Fair division allocation service ready")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    logger.info("Shutting down FAIRDIV REST API")


@app.get("/", tags=["Root"])
async def root() -> Dict[str, Any]:
    """Root endpoint with service information."""
    return {
        "service": "FAIRDIV REST API",
        "version": __version__,
        "description": "Fair division allocation service",
        "endpoints": {
            "allocate": "POST /allocate - Compute fair allocation",
            "health": "GET /health - Health check",
            "docs": "GET /docs - API documentation"
        }
    }


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check() -> HealthResponse:
    """
    Health check endpoint.

    Returns service status and version information.
    """
    return HealthResponse(
        status="healthy",
        service="FAIRDIV REST API",
        version=__version__
    )


@app.post("/allocate", response_model=AllocationResponse, tags=["Allocation"])
async def allocate(request: AllocationRequest) -> AllocationResponse:
    """
    Compute a fair allocation of assets between parties.

    This endpoint implements the core fair division algorithm:
    - Accepts assets (divisible/indivisible) and party preferences
    - Computes allocation optimizing for envy-freeness, proportionality, and efficiency
    - Returns detailed allocation with fairness metrics

    Args:
        request: Allocation request with config, parties, and assets

    Returns:
        Allocation response with asset assignments, party bundles, and fairness metrics

    Raises:
        HTTPException: If request validation fails or allocation cannot be computed
    """
    try:
        logger.info(f"Processing allocation request for {len(request.parties)} parties "
                   f"and {len(request.assets)} assets")

        # Validate request
        _validate_allocation_request(request)

        # Convert Pydantic models to dicts for engine
        parties_data = [p.model_dump() for p in request.parties]
        assets_data = [a.model_dump() for a in request.assets]
        config_data = request.config.model_dump()

        # Create engine and compute allocation
        engine = FairDivisionEngine(
            parties_data=parties_data,
            assets_data=assets_data,
            config=config_data
        )

        result = engine.compute_allocation()

        # Build response
        allocation_response = _build_response(
            engine=engine,
            result=result,
            request=request
        )

        logger.info(f"Allocation computed successfully. "
                   f"Envy-free: {allocation_response.fairness_metrics.is_envy_free}, "
                   f"Proportional: {allocation_response.fairness_metrics.is_proportional}")

        return allocation_response

    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid request: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Error computing allocation: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to compute allocation: {str(e)}"
        )


def _validate_allocation_request(request: AllocationRequest) -> None:
    """
    Validate allocation request for consistency.

    Args:
        request: The allocation request to validate

    Raises:
        ValueError: If validation fails
    """
    # Check that all preferences reference valid assets
    asset_ids = {a.id for a in request.assets}

    for party in request.parties:
        for asset_id in party.preferences.keys():
            if asset_id not in asset_ids:
                raise ValueError(
                    f"Party {party.id} has preference for unknown asset {asset_id}"
                )

        # Validate preference values based on mode
        if request.config.preference_mode == "stars":
            for asset_id, rating in party.preferences.items():
                if not (0 <= rating <= 5):
                    raise ValueError(
                        f"Star rating must be 0-5, got {rating} for asset {asset_id}"
                    )
        elif request.config.preference_mode == "points":
            total_points = sum(party.preferences.values())
            budget = request.config.total_points_budget or 100

            if total_points > budget * 1.01:  # Allow small rounding errors
                raise ValueError(
                    f"Party {party.id} allocated {total_points} points, "
                    f"exceeding budget of {budget}"
                )

    # Validate that at least one asset exists
    if not request.assets:
        raise ValueError("At least one asset is required")

    # Validate economic values
    for asset in request.assets:
        if asset.economic_value < 0:
            raise ValueError(f"Asset {asset.id} has negative economic value")

    logger.info("Request validation passed")


def _build_response(
    engine: FairDivisionEngine,
    result: Dict[str, Any],
    request: AllocationRequest
) -> AllocationResponse:
    """
    Build the allocation response from engine results.

    Args:
        engine: The fair division engine instance
        result: Raw allocation result from engine
        request: Original request

    Returns:
        Formatted allocation response
    """
    # Extract results
    allocation_data = result['allocation']
    cash_transfers = result['cash_transfers']
    metrics = result['metrics']

    # Build asset allocations
    asset_allocations = [
        AssetAllocation(**alloc) for alloc in allocation_data
    ]

    # Rebuild allocation dicts for bundle computation
    indiv_allocation = {}
    div_allocation = {}

    for alloc in allocation_data:
        asset_id = alloc['asset_id']
        asset = next(a for a in request.assets if a.id == asset_id)

        if asset.divisible:
            div_allocation[asset_id] = alloc['allocations']
        else:
            # Indivisible asset assigned to single party
            if alloc['allocations']:
                party_id = list(alloc['allocations'].keys())[0]
                indiv_allocation[asset_id] = party_id

    # Get party bundles
    bundles_data = engine.get_party_bundles(
        indiv_allocation=indiv_allocation,
        div_allocation=div_allocation,
        cash_transfers=cash_transfers
    )

    party_bundles = [PartyBundle(**bundle) for bundle in bundles_data]

    # Build fairness metrics
    fairness_metrics = FairnessMetrics(**metrics)

    # Compute total cash transfers
    total_cash = sum(abs(ct) for ct in cash_transfers.values())

    # Generate warnings
    warnings = []

    if not metrics['is_envy_free']:
        warnings.append(
            f"Allocation is not envy-free. Max envy: {metrics['max_envy']:.3f}. "
            f"{len(metrics['envy_pairs'])} envy pairs detected."
        )

    if not metrics['is_proportional']:
        warnings.append(
            "Allocation is not fully proportional. Some parties receive less than "
            "their fair share (1/n of total value by their valuation)."
        )

    if total_cash > 0 and not request.config.allow_cash_compensation:
        warnings.append(
            "Perfect fairness may require cash compensation, but it is disabled."
        )

    # Build diagnostics
    diagnostics = {
        'algorithm_version': __version__,
        'n_parties': len(request.parties),
        'n_assets': len(request.assets),
        'n_indivisible': sum(1 for a in request.assets if not a.divisible),
        'n_divisible': sum(1 for a in request.assets if a.divisible),
        'preference_mode': request.config.preference_mode,
        'total_economic_value': sum(a.economic_value for a in request.assets),
        'cash_compensation_used': request.config.allow_cash_compensation
    }

    return AllocationResponse(
        success=True,
        allocation=asset_allocations,
        party_bundles=party_bundles,
        fairness_metrics=fairness_metrics,
        total_cash_transfers=total_cash,
        diagnostics=diagnostics,
        warnings=warnings
    )


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler for uncaught errors."""
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "error": str(exc)
        }
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        log_level="info",
        reload=False
    )
