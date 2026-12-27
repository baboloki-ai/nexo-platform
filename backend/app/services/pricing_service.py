"""Botswana distance-based fare engine.

Suggested fare = estimated trip distance × configured rate per kilometre.
Default rate is P2.50/km. There is no base, fixed minimum, or maximum fare.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app import config
from app.services.distance_provider import (
    TripDistanceEstimate,
    get_trip_distance_provider,
)
from app.utils.money import quantize_pula


PASSENGER_OFFER_INCREMENTS = (
    Decimal("0.00"),
    Decimal("5.00"),
    Decimal("10.00"),
    Decimal("20.00"),
)

DISTANCE_SOURCE_NONE = "unavailable"



@dataclass(frozen=True)
class FareQuote:
    estimated_trip_distance_km: Decimal | None
    distance_source: str
    is_road_distance: bool
    recommended_fare: Decimal
    minimum_offer: Decimal
    base_fare: Decimal
    fare_per_km: Decimal
    offer_options: list[Decimal]


class PricingService:

    @staticmethod
    def base_fare() -> Decimal:
        """NEXO does not charge a base fare."""
        return Decimal("0.00")

    @staticmethod
    def fare_per_km() -> Decimal:
        return quantize_pula(config.NEXO_FARE_PER_KM)

    @staticmethod
    def recommended_fare_from_distance(
        distance_km: Decimal | float | None,
    ) -> Decimal:
        """Calculate the suggested fare using distance only."""
        if distance_km is None:
            return Decimal("0.00")

        distance = Decimal(str(distance_km))

        if distance < 0:
            distance = Decimal("0")

        return quantize_pula(
            distance * PricingService.fare_per_km()
        )

    @staticmethod
    def passenger_offer_options(
        recommended_fare: Decimal | float,
    ) -> list[Decimal]:
        """Generate positive fare suggestions without a fixed minimum."""
        recommended = quantize_pula(recommended_fare)

        amounts: list[Decimal] = []
        seen: set[Decimal] = set()

        for increment in PASSENGER_OFFER_INCREMENTS:
            amount = quantize_pula(recommended + increment)

            if amount > 0 and amount not in seen:
                seen.add(amount)
                amounts.append(amount)

        return amounts

    @staticmethod
    def quote_from_estimate(
        estimate: TripDistanceEstimate | None,
    ) -> FareQuote:

        distance_km = estimate.km if estimate is not None else None

        recommended = PricingService.recommended_fare_from_distance(
            distance_km
        )

        return FareQuote(
            estimated_trip_distance_km=distance_km,
            distance_source=(
                estimate.source
                if estimate is not None
                else DISTANCE_SOURCE_NONE
            ),
            is_road_distance=(
                estimate.is_road_distance
                if estimate is not None
                else False
            ),
            recommended_fare=recommended,
            minimum_offer=Decimal("0.00"),
            base_fare=Decimal("0.00"),
            fare_per_km=PricingService.fare_per_km(),
            offer_options=PricingService.passenger_offer_options(
                recommended
            ),
        )

    @staticmethod
    def quote_trip(
        pickup_latitude: float | None,
        pickup_longitude: float | None,
        destination_latitude: float | None,
        destination_longitude: float | None,
    ) -> FareQuote:

        estimate = get_trip_distance_provider().estimate(
            pickup_latitude,
            pickup_longitude,
            destination_latitude,
            destination_longitude,
        )

        return PricingService.quote_from_estimate(estimate)

    @staticmethod
    def serialize_quote(quote: FareQuote) -> dict:
        return {
            "estimated_trip_distance_km": (
                float(quote.estimated_trip_distance_km)
                if quote.estimated_trip_distance_km is not None
                else None
            ),
            "distance_source": quote.distance_source,
            "is_road_distance": quote.is_road_distance,
            "recommended_fare": float(quote.recommended_fare),
            "minimum_offer": float(quote.minimum_offer),
            "base_fare": float(quote.base_fare),
            "fare_per_km": float(quote.fare_per_km),
            "offer_options": [
                float(amount) for amount in quote.offer_options
            ],
        }