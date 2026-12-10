"""Everything a job handler needs, built once per process."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ghosted_engine.clock import Clock, CompressedClock, RealClock
from ghosted_engine.config import Settings
from ghosted_engine.doors.browser import BrowserPool
from ghosted_engine.llm.gateway import LLMGateway
from ghosted_engine.shop.transport import LabMailTransport, MailTransport, ResendTransport
from ghosted_engine.store.models import Shop
from ghosted_engine.web.fetch import Fetcher


@dataclass
class Engine:
    settings: Settings
    sm: async_sessionmaker[AsyncSession]
    gateway: LLMGateway
    browsers: BrowserPool = field(default_factory=BrowserPool)
    fetcher: Fetcher = field(default_factory=Fetcher)

    def clock_for(self, shop: Shop) -> Clock:
        if shop.clock_mode == "compressed" and shop.anchor_real and shop.anchor_sim:
            return CompressedClock(
                anchor_real=shop.anchor_real, anchor_sim=shop.anchor_sim, factor=shop.compression
            )
        return RealClock()

    def transport_for(self, shop: Shop) -> MailTransport | None:
        if shop.mode == "lab" and shop.lab_base_url:
            return LabMailTransport(
                shop.lab_base_url, self.settings.inbound_hmac_secret.get_secret_value()
            )
        key = self.settings.resend_api_key.get_secret_value()
        return ResendTransport(key) if key else None

    def run_kind(self, shop: Shop) -> str:
        return "lab" if shop.mode == "lab" else "real"
