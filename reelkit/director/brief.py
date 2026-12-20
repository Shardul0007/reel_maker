"""The brief: what the shop owner gives (shop, facts, photos with a line about each, what to promote)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import Field

from .schema import OwnerFacts, ShopSpec, Strict


class ImageInfo(Strict):
    path: str
    about: str = Field(min_length=3, max_length=200, description="what the photo shows, from the owner or the app")


class Brief(Strict):
    shop: ShopSpec
    facts: OwnerFacts = Field(default_factory=OwnerFacts)
    category: Literal["clothing", "jewellery", "sweets", "cafe", "salon", "other"] = "other"
    product: str = Field(min_length=1, max_length=80, description="what to promote, in the owner's words")
    theme: Optional[str] = Field(None, max_length=30, description="festival or moment, e.g. Diwali")
    notes: Optional[str] = Field(None, max_length=300, description="anything else the owner said")
    language: Literal["hinglish", "hindi", "english"] = "hinglish"
    images: list[ImageInfo] = Field(min_length=1, max_length=8)
    template: Optional[str] = Field(None, description="set when the owner chose the template")
    recent_hooks: list[str] = Field(default_factory=list, max_length=20, description="hooks used lately, not to repeat")

    def owner_words(self) -> str:
        """Everything the owner said, for checking claims against."""
        f = self.facts
        return " ".join([self.product, self.notes or "", *f.prices, *f.offers, *f.claims]).lower()
