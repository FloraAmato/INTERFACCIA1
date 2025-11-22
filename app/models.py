"""
Pydantic models for FAIRDIV REST API.

Defines request and response schemas for fair division allocation.
"""

from typing import Any, Dict, List, Optional, Literal
from pydantic import BaseModel, Field, field_validator


class Config(BaseModel):
    """Configuration for the allocation algorithm."""

    preference_mode: Literal["stars", "points"] = Field(
        ...,
        description="How preferences are expressed: 'stars' (1-5 ratings) or 'points' (budget allocation)"
    )
    total_points_budget: Optional[int] = Field(
        default=100,
        description="Total points each party can allocate (used in points mode)"
    )
    allow_cash_compensation: bool = Field(
        default=True,
        description="Whether monetary transfers are allowed to achieve fairness"
    )
    cash_source: Literal["existing_assets", "external"] = Field(
        default="external",
        description="Source of cash for compensation"
    )
    max_net_transfer_per_party: Optional[float] = Field(
        default=None,
        description="Maximum net cash transfer per party (null = unlimited)"
    )
    fairness_priority: List[Literal["envy_free", "proportional", "utilitarian"]] = Field(
        default=["envy_free", "proportional", "utilitarian"],
        description="Priority order for fairness criteria"
    )
    tie_breaking: Literal["random", "lexicographic", "minimize_cash_transfers"] = Field(
        default="minimize_cash_transfers",
        description="Method for breaking ties in allocations"
    )


class Party(BaseModel):
    """A party participating in the division."""

    id: str = Field(..., description="Unique party identifier")
    name: str = Field(..., description="Party display name")
    preferences: Dict[str, float] = Field(
        ...,
        description="Asset preferences: asset_id -> rating/points"
    )

    @field_validator('preferences')
    @classmethod
    def validate_preferences(cls, v):
        """Ensure all preference values are non-negative."""
        for asset_id, value in v.items():
            if value < 0:
                raise ValueError(f"Preference value for {asset_id} must be non-negative")
        return v


class Asset(BaseModel):
    """An asset to be divided."""

    id: str = Field(..., description="Unique asset identifier")
    name: str = Field(..., description="Asset display name")
    economic_value: float = Field(..., ge=0, description="Fair market value")
    divisible: bool = Field(..., description="Whether asset can be divided")
    min_fraction: Optional[float] = Field(
        default=None,
        ge=0,
        le=1,
        description="Minimum fraction that can be allocated (for divisible assets)"
    )
    max_fraction: Optional[float] = Field(
        default=None,
        ge=0,
        le=1,
        description="Maximum fraction for a single party (for divisible assets)"
    )


class AllocationRequest(BaseModel):
    """Request to compute a fair allocation."""

    config: Config
    parties: List[Party] = Field(..., min_length=1)
    assets: List[Asset] = Field(..., min_length=1)

    @field_validator('parties')
    @classmethod
    def validate_parties(cls, v):
        """Ensure party IDs are unique."""
        ids = [p.id for p in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Party IDs must be unique")
        return v

    @field_validator('assets')
    @classmethod
    def validate_assets(cls, v):
        """Ensure asset IDs are unique."""
        ids = [a.id for a in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Asset IDs must be unique")
        return v


class AssetAllocation(BaseModel):
    """Allocation of a single asset."""

    asset_id: str
    asset_name: str
    allocations: Dict[str, float] = Field(
        ...,
        description="Party allocations: party_id -> fraction (0-1)"
    )
    economic_value: float


class PartyBundle(BaseModel):
    """A party's allocated bundle."""

    party_id: str
    party_name: str
    assets_received: Dict[str, float] = Field(
        ...,
        description="Assets received: asset_id -> fraction"
    )
    total_economic_value: float = Field(..., description="Total market value received")
    total_utility: float = Field(..., description="Utility according to party's preferences")
    cash_transfer: float = Field(
        ...,
        description="Cash transfer (positive = receives, negative = pays)"
    )
    final_value: float = Field(
        ...,
        description="Total value including cash transfer"
    )


class FairnessMetrics(BaseModel):
    """Fairness and efficiency metrics for the allocation."""

    is_envy_free: bool = Field(..., description="Whether allocation is envy-free")
    is_proportional: bool = Field(
        ...,
        description="Whether each party gets at least 1/n of total value (by their valuation)"
    )
    total_utility: float = Field(..., description="Sum of all parties' utilities")
    max_envy: float = Field(
        ...,
        description="Maximum envy (0 = envy-free, positive = someone envies another)"
    )
    envy_pairs: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Pairs of parties where envy exists: [{envious: X, envied: Y, envy_amount: float}]"
    )
    proportionality_ratios: Dict[str, float] = Field(
        ...,
        description="Each party's value / fair_share ratio (party_id -> ratio)"
    )
    nash_welfare: float = Field(
        ...,
        description="Product of utilities (geometric mean for fairness)"
    )


class AllocationResponse(BaseModel):
    """Response containing the computed allocation."""

    success: bool
    allocation: List[AssetAllocation]
    party_bundles: List[PartyBundle]
    fairness_metrics: FairnessMetrics
    total_cash_transfers: float = Field(
        ...,
        description="Sum of absolute cash transfers"
    )
    diagnostics: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional diagnostic information"
    )
    warnings: List[str] = Field(
        default_factory=list,
        description="Any warnings or notes about the allocation"
    )


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    service: str
    version: str
