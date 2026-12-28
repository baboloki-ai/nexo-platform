import asyncio
from typing import Dict

from fastapi import WebSocket
from app import config

class ConnectionManager:
    """
    Manages all active WebSocket connections for NEXO.

    Separate connection pools are maintained for:
    - Drivers
    - Passengers
    """

    def __init__(self):
        self.driver_connections: Dict[int, WebSocket] = {}
        self.passenger_connections: Dict[int, WebSocket] = {}

    # ==========================================================
    # Driver Connections
    # ==========================================================

    async def connect_driver(
        self,
        driver_id: int,
        websocket: WebSocket
    ):
        await websocket.accept()

        self.driver_connections[driver_id] = websocket

        print("\n========== DRIVER CONNECTED ==========")
        print(f"Driver ID      : {driver_id}")
        print(f"Connected      : {list(self.driver_connections.keys())}")
        print("======================================\n")

    def disconnect_driver(
        self,
        driver_id: int,
        websocket: WebSocket | None = None,
    ):
        # Only drop the slot if it still points at this socket (reconnect-safe).
        current = self.driver_connections.get(driver_id)
        if current is None:
            return
        if websocket is not None and current is not websocket:
            return

        self.driver_connections.pop(driver_id, None)

        print("\n========== DRIVER DISCONNECTED ==========")
        print(f"Driver ID      : {driver_id}")
        print(f"Connected      : {list(self.driver_connections.keys())}")
        print("=========================================\n")

    async def send_to_driver(
        self,
        driver_id: int,
        message: dict
    ) -> bool:
        websocket = self.driver_connections.get(driver_id)

        if websocket is None:
            print(f"Driver {driver_id} is not connected.")
            return False

        try:
            await asyncio.wait_for(
                websocket.send_json(message),
                timeout=config.WEBSOCKET_SEND_TIMEOUT_SECONDS,
            )
            print(f"Message successfully sent to Driver {driver_id}")
            return True

        except Exception as exc:
            print(f"Failed sending to Driver {driver_id}: {repr(exc)}")
            self.disconnect_driver(driver_id, websocket)
            return False

    # ==========================================================
    # Passenger Connections
    # ==========================================================

    async def connect_passenger(
        self,
        passenger_id: int,
        websocket: WebSocket
    ):
        await websocket.accept()
        print(f"Manager ID: {id(self)}")
        self.passenger_connections[passenger_id] = websocket

        print("\n========== PASSENGER CONNECTED ==========")
        print(f"Passenger ID   : {passenger_id}")
        print(f"Connected      : {list(self.passenger_connections.keys())}")
        print("=========================================\n")

    def disconnect_passenger(
        self,
        passenger_id: int,
        websocket: WebSocket | None = None,
    ):
        # Only drop the slot if it still points at this socket (reconnect-safe).
        current = self.passenger_connections.get(passenger_id)
        if current is None:
            return
        if websocket is not None and current is not websocket:
            return

        self.passenger_connections.pop(passenger_id, None)

        print("\n======= PASSENGER DISCONNECTED =======")
        print(f"Passenger ID   : {passenger_id}")
        print(f"Connected      : {list(self.passenger_connections.keys())}")
        print("======================================\n")

    async def send_to_passenger(
        self,
        passenger_id: int,
        message: dict
    ) -> bool:
        websocket = self.passenger_connections.get(passenger_id)

        if websocket is None:
            print(f"Passenger {passenger_id} is not connected.")
            return False

        try:
            await asyncio.wait_for(
               websocket.send_json(message),
               timeout=config.WEBSOCKET_SEND_TIMEOUT_SECONDS,
)
            print(f"Message successfully sent to Passenger {passenger_id}")
            return True

        except Exception as exc:
            print(f"Failed sending to Passenger {passenger_id}: {repr(exc)}")
            self.disconnect_passenger(passenger_id, websocket)
            return False
manager = ConnectionManager()