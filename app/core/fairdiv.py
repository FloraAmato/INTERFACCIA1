"""
Core fair division algorithm implementation.

Implements allocation logic for dividing assets fairly between parties,
with support for indivisible/divisible assets and cash compensation.
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from itertools import product
import logging

logger = logging.getLogger(__name__)


class FairDivisionEngine:
    """
    Engine for computing fair divisions of assets.

    Implements allocation strategies based on:
    - Envy-freeness (or approximations like EF1)
    - Proportionality (each party gets >= 1/n share)
    - Utilitarian efficiency (maximize total utility)
    """

    def __init__(self, parties_data: List[dict], assets_data: List[dict], config: dict):
        """
        Initialize the fair division engine.

        Args:
            parties_data: List of party dictionaries with id, name, preferences
            assets_data: List of asset dictionaries with id, name, economic_value, divisible
            config: Configuration dictionary with preference_mode, etc.
        """
        self.parties = parties_data
        self.assets = assets_data
        self.config = config

        self.party_ids = [p['id'] for p in parties_data]
        self.asset_ids = [a['id'] for a in assets_data]
        self.n_parties = len(self.party_ids)
        self.n_assets = len(self.asset_ids)

        # Build utility matrix: utilities[party_idx][asset_idx]
        self.utilities = self._build_utility_matrix()

        # Economic values
        self.economic_values = {a['id']: a['economic_value'] for a in assets_data}
        self.total_economic_value = sum(self.economic_values.values())

        # Asset properties
        self.divisible = {a['id']: a['divisible'] for a in assets_data}

        # Separate indivisible and divisible assets
        self.indivisible_assets = [a['id'] for a in assets_data if not a['divisible']]
        self.divisible_assets = [a['id'] for a in assets_data if a['divisible']]

    def _build_utility_matrix(self) -> np.ndarray:
        """
        Build normalized utility matrix from preferences.

        Returns:
            numpy array of shape (n_parties, n_assets) with normalized utilities [0, 1]
        """
        utilities = np.zeros((self.n_parties, self.n_assets))

        for p_idx, party in enumerate(self.parties):
            prefs = party['preferences']

            if self.config['preference_mode'] == 'stars':
                # Star ratings: normalize by max rating (typically 5)
                max_rating = 5.0
                for a_idx, asset_id in enumerate(self.asset_ids):
                    rating = prefs.get(asset_id, 0)
                    utilities[p_idx, a_idx] = rating / max_rating

            elif self.config['preference_mode'] == 'points':
                # Points: normalize by total points allocated by this party
                total_points = sum(prefs.values())
                if total_points == 0:
                    # Equal distribution if no points allocated
                    utilities[p_idx, :] = 1.0 / self.n_assets
                else:
                    for a_idx, asset_id in enumerate(self.asset_ids):
                        points = prefs.get(asset_id, 0)
                        utilities[p_idx, a_idx] = points / total_points

        return utilities

    def compute_allocation(self) -> Dict:
        """
        Compute the fair allocation.

        Returns:
            Dictionary with allocation results
        """
        # Step 1: Allocate indivisible assets
        indiv_allocation = self._allocate_indivisible_assets()

        # Step 2: Allocate divisible assets
        div_allocation = self._allocate_divisible_assets(indiv_allocation)

        # Step 3: Compute cash compensation if allowed
        cash_transfers = self._compute_cash_compensation(
            indiv_allocation, div_allocation
        )

        # Step 4: Build final allocation structure
        allocation = self._build_allocation_result(
            indiv_allocation, div_allocation, cash_transfers
        )

        # Step 5: Compute fairness metrics
        metrics = self._compute_fairness_metrics(
            indiv_allocation, div_allocation, cash_transfers
        )

        return {
            'allocation': allocation,
            'cash_transfers': cash_transfers,
            'metrics': metrics
        }

    def _allocate_indivisible_assets(self) -> Dict[str, str]:
        """
        Allocate indivisible assets to parties.

        Uses a strategy that approximates envy-freeness and maximizes welfare.
        For small numbers of assets, tries all possible allocations.
        For larger sets, uses a greedy heuristic.

        Returns:
            Dictionary mapping asset_id -> party_id
        """
        if not self.indivisible_assets:
            return {}

        # For small problem sizes, enumerate all possible allocations
        if len(self.indivisible_assets) <= 10 and self.n_parties <= 4:
            return self._optimal_indivisible_allocation()
        else:
            return self._greedy_indivisible_allocation()

    def _optimal_indivisible_allocation(self) -> Dict[str, str]:
        """
        Find optimal allocation by trying all possibilities (brute force).

        Returns:
            Best allocation found
        """
        best_allocation = None
        best_score = -float('inf')

        # Generate all possible allocations
        n_indiv = len(self.indivisible_assets)

        # Each asset can go to any party
        for assignment in product(range(self.n_parties), repeat=n_indiv):
            allocation = {
                asset_id: self.party_ids[party_idx]
                for asset_id, party_idx in zip(self.indivisible_assets, assignment)
            }

            # Score this allocation
            score = self._score_allocation(allocation)

            if score > best_score:
                best_score = score
                best_allocation = allocation

        return best_allocation

    def _greedy_indivisible_allocation(self) -> Dict[str, str]:
        """
        Greedy allocation: iteratively assign assets to maximize fairness.

        Returns:
            Greedy allocation
        """
        allocation = {}

        # Sort assets by total value (economic * average utility)
        asset_scores = []
        for asset_id in self.indivisible_assets:
            a_idx = self.asset_ids.index(asset_id)
            avg_utility = np.mean(self.utilities[:, a_idx])
            score = self.economic_values[asset_id] * avg_utility
            asset_scores.append((score, asset_id))

        asset_scores.sort(reverse=True)

        # Assign assets one by one to the party with lowest current value
        party_values = {pid: 0.0 for pid in self.party_ids}

        for _, asset_id in asset_scores:
            # Find party with lowest current utility
            a_idx = self.asset_ids.index(asset_id)

            best_party = None
            best_metric = -float('inf')

            for p_idx, party_id in enumerate(self.party_ids):
                # Metric: utility gain for this party minus current total
                utility_gain = self.utilities[p_idx, a_idx]
                current_total = party_values[party_id]

                # Prefer parties with less so far
                metric = utility_gain - current_total * 0.5

                if metric > best_metric:
                    best_metric = metric
                    best_party = party_id

            allocation[asset_id] = best_party

            # Update party value
            p_idx = self.party_ids.index(best_party)
            party_values[best_party] += self.utilities[p_idx, a_idx]

        return allocation

    def _score_allocation(self, allocation: Dict[str, str]) -> float:
        """
        Score an allocation based on fairness criteria.

        Higher score = better allocation.

        Args:
            allocation: asset_id -> party_id mapping for indivisible assets

        Returns:
            Score (higher is better)
        """
        # Compute utility each party gets from this allocation
        party_utilities = np.zeros(self.n_parties)

        for asset_id, party_id in allocation.items():
            p_idx = self.party_ids.index(party_id)
            a_idx = self.asset_ids.index(asset_id)
            party_utilities[p_idx] += self.utilities[p_idx, a_idx]

        # Avoid log(0) in Nash welfare
        party_utilities = np.maximum(party_utilities, 1e-6)

        # Combine multiple criteria
        # 1. Nash welfare (product of utilities) - promotes fairness
        nash_welfare = np.prod(party_utilities) ** (1.0 / self.n_parties)

        # 2. Total utility (sum) - promotes efficiency
        total_utility = np.sum(party_utilities)

        # 3. Minimum utility (maximin) - promotes proportionality
        min_utility = np.min(party_utilities)

        # Weighted combination based on fairness priority
        priorities = self.config.get('fairness_priority',
                                     ['envy_free', 'proportional', 'utilitarian'])

        weights = {'nash': 1.0, 'min': 0.5, 'total': 0.3}

        if 'envy_free' in priorities[:2]:
            weights['nash'] = 2.0  # Nash welfare correlates with envy-freeness
        if 'proportional' in priorities[:2]:
            weights['min'] = 1.5  # Maximin promotes proportionality
        if 'utilitarian' in priorities[:2]:
            weights['total'] = 1.0

        score = (weights['nash'] * nash_welfare +
                 weights['min'] * min_utility +
                 weights['total'] * total_utility * 0.1)

        return score

    def _allocate_divisible_assets(self,
                                   indiv_allocation: Dict[str, str]) -> Dict[str, Dict[str, float]]:
        """
        Allocate divisible assets to balance utilities.

        Args:
            indiv_allocation: Already-allocated indivisible assets

        Returns:
            Dictionary: asset_id -> {party_id: fraction}
        """
        if not self.divisible_assets:
            return {}

        # Compute current utilities from indivisible allocation
        current_utilities = np.zeros(self.n_parties)

        for asset_id, party_id in indiv_allocation.items():
            p_idx = self.party_ids.index(party_id)
            a_idx = self.asset_ids.index(asset_id)
            current_utilities[p_idx] += self.utilities[p_idx, a_idx]

        # Target: equal utility for all parties (or proportional if specified)
        target_utility = np.mean(current_utilities)

        div_allocation = {}

        # For each divisible asset, allocate to balance utilities
        for asset_id in self.divisible_assets:
            a_idx = self.asset_ids.index(asset_id)

            # Compute deficit for each party
            deficits = target_utility - current_utilities
            deficits = np.maximum(deficits, 0)  # Only positive deficits

            # Allocate proportionally to utility * deficit
            allocation_scores = self.utilities[:, a_idx] * (1 + deficits)
            total_score = np.sum(allocation_scores)

            if total_score > 0:
                fractions = allocation_scores / total_score
            else:
                # Equal split if no clear preference
                fractions = np.ones(self.n_parties) / self.n_parties

            # Build allocation dict
            div_allocation[asset_id] = {
                party_id: fractions[p_idx]
                for p_idx, party_id in enumerate(self.party_ids)
                if fractions[p_idx] > 1e-6  # Only include non-negligible fractions
            }

            # Update current utilities
            current_utilities += self.utilities[:, a_idx] * fractions

        return div_allocation

    def _compute_cash_compensation(self,
                                  indiv_allocation: Dict[str, str],
                                  div_allocation: Dict[str, Dict[str, float]]) -> Dict[str, float]:
        """
        Compute cash transfers to achieve fairness.

        Args:
            indiv_allocation: Indivisible asset allocation
            div_allocation: Divisible asset allocation

        Returns:
            Dictionary: party_id -> cash_transfer (positive = receives, negative = pays)
        """
        if not self.config.get('allow_cash_compensation', False):
            return {pid: 0.0 for pid in self.party_ids}

        # Compute economic value received by each party
        party_economic_values = {pid: 0.0 for pid in self.party_ids}

        # From indivisible assets
        for asset_id, party_id in indiv_allocation.items():
            party_economic_values[party_id] += self.economic_values[asset_id]

        # From divisible assets
        for asset_id, allocations in div_allocation.items():
            for party_id, fraction in allocations.items():
                party_economic_values[party_id] += self.economic_values[asset_id] * fraction

        # Target: equal economic value for all (fair share = 1/n)
        fair_share = self.total_economic_value / self.n_parties

        # Compute transfers
        cash_transfers = {}
        for party_id in self.party_ids:
            # Positive = receives money, negative = pays money
            transfer = fair_share - party_economic_values[party_id]

            # Apply max transfer limit if specified
            max_transfer = self.config.get('max_net_transfer_per_party')
            if max_transfer is not None:
                transfer = np.clip(transfer, -max_transfer, max_transfer)

            cash_transfers[party_id] = transfer

        # Ensure transfers sum to zero (budget balance)
        total_transfer = sum(cash_transfers.values())
        if abs(total_transfer) > 1e-6:
            # Adjust proportionally
            adjustment = total_transfer / self.n_parties
            for party_id in self.party_ids:
                cash_transfers[party_id] -= adjustment

        return cash_transfers

    def _build_allocation_result(self,
                                indiv_allocation: Dict[str, str],
                                div_allocation: Dict[str, Dict[str, float]],
                                cash_transfers: Dict[str, float]) -> List[Dict]:
        """
        Build the allocation result structure.

        Returns:
            List of asset allocations
        """
        allocation = []

        # Indivisible assets
        for asset_id in self.indivisible_assets:
            party_id = indiv_allocation.get(asset_id)
            asset = next(a for a in self.assets if a['id'] == asset_id)

            allocation.append({
                'asset_id': asset_id,
                'asset_name': asset['name'],
                'allocations': {party_id: 1.0} if party_id else {},
                'economic_value': asset['economic_value']
            })

        # Divisible assets
        for asset_id in self.divisible_assets:
            allocations = div_allocation.get(asset_id, {})
            asset = next(a for a in self.assets if a['id'] == asset_id)

            allocation.append({
                'asset_id': asset_id,
                'asset_name': asset['name'],
                'allocations': allocations,
                'economic_value': asset['economic_value']
            })

        return allocation

    def _compute_fairness_metrics(self,
                                 indiv_allocation: Dict[str, str],
                                 div_allocation: Dict[str, Dict[str, float]],
                                 cash_transfers: Dict[str, float]) -> Dict:
        """
        Compute fairness and efficiency metrics.

        Returns:
            Dictionary of metrics
        """
        # Compute each party's utility and economic value
        party_utilities = np.zeros(self.n_parties)
        party_economic_values = np.zeros(self.n_parties)

        for p_idx, party_id in enumerate(self.party_ids):
            # Utility from indivisible assets
            for asset_id, owner_id in indiv_allocation.items():
                if owner_id == party_id:
                    a_idx = self.asset_ids.index(asset_id)
                    party_utilities[p_idx] += self.utilities[p_idx, a_idx]
                    party_economic_values[p_idx] += self.economic_values[asset_id]

            # Utility from divisible assets
            for asset_id, allocations in div_allocation.items():
                fraction = allocations.get(party_id, 0.0)
                a_idx = self.asset_ids.index(asset_id)
                party_utilities[p_idx] += self.utilities[p_idx, a_idx] * fraction
                party_economic_values[p_idx] += self.economic_values[asset_id] * fraction

            # Add cash transfer to economic value
            party_economic_values[p_idx] += cash_transfers.get(party_id, 0.0)

        # Check envy-freeness
        envy_matrix = np.zeros((self.n_parties, self.n_parties))
        for i in range(self.n_parties):
            for j in range(self.n_parties):
                if i != j:
                    # How much does party i envy party j?
                    # Compute what party i would value party j's bundle
                    j_utility_for_i = 0.0

                    # Indivisible assets
                    for asset_id, owner_id in indiv_allocation.items():
                        if owner_id == self.party_ids[j]:
                            a_idx = self.asset_ids.index(asset_id)
                            j_utility_for_i += self.utilities[i, a_idx]

                    # Divisible assets
                    for asset_id, allocations in div_allocation.items():
                        fraction = allocations.get(self.party_ids[j], 0.0)
                        a_idx = self.asset_ids.index(asset_id)
                        j_utility_for_i += self.utilities[i, a_idx] * fraction

                    envy = j_utility_for_i - party_utilities[i]
                    envy_matrix[i, j] = max(0, envy)

        max_envy = np.max(envy_matrix)
        is_envy_free = (max_envy < 1e-6)

        # Find envy pairs
        envy_pairs = []
        for i in range(self.n_parties):
            for j in range(self.n_parties):
                if envy_matrix[i, j] > 1e-4:
                    envy_pairs.append({
                        'envious': self.party_ids[i],
                        'envied': self.party_ids[j],
                        'envy_amount': float(envy_matrix[i, j])
                    })

        # Check proportionality
        fair_share_utility = 1.0 / self.n_parties  # Each party should get >= 1/n
        proportionality_ratios = {}
        is_proportional = True

        for p_idx, party_id in enumerate(self.party_ids):
            ratio = party_utilities[p_idx] / fair_share_utility if fair_share_utility > 0 else 1.0
            proportionality_ratios[party_id] = float(ratio)
            if ratio < 0.99:  # Allow small numerical errors
                is_proportional = False

        # Nash welfare (geometric mean of utilities)
        utilities_safe = np.maximum(party_utilities, 1e-10)
        nash_welfare = float(np.prod(utilities_safe) ** (1.0 / self.n_parties))

        # Total utility
        total_utility = float(np.sum(party_utilities))

        return {
            'is_envy_free': is_envy_free,
            'is_proportional': is_proportional,
            'total_utility': total_utility,
            'max_envy': float(max_envy),
            'envy_pairs': envy_pairs,
            'proportionality_ratios': proportionality_ratios,
            'nash_welfare': nash_welfare
        }

    def get_party_bundles(self,
                         indiv_allocation: Dict[str, str],
                         div_allocation: Dict[str, Dict[str, float]],
                         cash_transfers: Dict[str, float]) -> List[Dict]:
        """
        Get detailed bundle information for each party.

        Returns:
            List of party bundle dictionaries
        """
        bundles = []

        for p_idx, party_id in enumerate(self.party_ids):
            party = next(p for p in self.parties if p['id'] == party_id)

            assets_received = {}
            total_economic_value = 0.0
            total_utility = 0.0

            # Indivisible assets
            for asset_id, owner_id in indiv_allocation.items():
                if owner_id == party_id:
                    assets_received[asset_id] = 1.0
                    a_idx = self.asset_ids.index(asset_id)
                    total_utility += self.utilities[p_idx, a_idx]
                    total_economic_value += self.economic_values[asset_id]

            # Divisible assets
            for asset_id, allocations in div_allocation.items():
                fraction = allocations.get(party_id, 0.0)
                if fraction > 1e-6:
                    assets_received[asset_id] = fraction
                    a_idx = self.asset_ids.index(asset_id)
                    total_utility += self.utilities[p_idx, a_idx] * fraction
                    total_economic_value += self.economic_values[asset_id] * fraction

            cash_transfer = cash_transfers.get(party_id, 0.0)
            final_value = total_economic_value + cash_transfer

            bundles.append({
                'party_id': party_id,
                'party_name': party['name'],
                'assets_received': assets_received,
                'total_economic_value': total_economic_value,
                'total_utility': total_utility,
                'cash_transfer': cash_transfer,
                'final_value': final_value
            })

        return bundles
