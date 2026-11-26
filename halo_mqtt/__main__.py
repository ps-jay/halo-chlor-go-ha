from __future__ import annotations

import asyncio
import logging

from .config import Settings
from .core import Controller
from .driver import make_driver
from .mqtt_adapter import MqttAdapter


async def main() -> None:
    settings = Settings.from_env()
    driver = make_driver(settings)
    controller = Controller(driver, settings.poll_interval)
    try:
        await MqttAdapter(settings, controller).run_forever()
    finally:
        driver.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
