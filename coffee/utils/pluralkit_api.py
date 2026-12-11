import logging

import aiohttp


class PluralKitAPI:
    _logger: logging.Logger
    _session: aiohttp.ClientSession

    def __init__(self):
        self._logger = logging.getLogger("utils.PluralKitAPI")
        self._session = aiohttp.ClientSession(base_url="https://api.pluralkit.me/v2/")

    async def get_original_author(self, message_id: int) -> int | None:
        """Tries to get the original author of the given message.

        :param message_id: The webhook message to check.
        :returns: The original author's user ID, or None if this was not a proxied message.
        """
        async with self._session.get(f"messages/{message_id}") as response:
            if response.status == 404:
                return None

            try:
                response.raise_for_status()
                data = await response.json()
                return int(data["sender"])
            except aiohttp.ClientResponseError as cre:
                self._logger.error(
                    "Could not fetch PluralKit message for %d. status=%d, reason: %s",
                    message_id,
                    cre.code,
                    cre.message,
                )
            except ValueError:
                pass

            return None
