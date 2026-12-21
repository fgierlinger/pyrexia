from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

PLAUSIBLE_CELSIUS = [MinValueValidator(Decimal("35")), MaxValueValidator(Decimal("42"))]


class User(AbstractUser):
    """Someone who can log in. Not linked to the persons whose health is logged."""


class HouseholdSettings(models.Model):
    """The settings everyone in the household shares: a single row, always pk 1."""

    subfebrile_from = models.DecimalField(
        "Subfebrile from",
        max_digits=3,
        decimal_places=1,
        default=Decimal("37.5"),
        validators=PLAUSIBLE_CELSIUS,
    )
    febrile_from = models.DecimalField(
        "Febrile from",
        max_digits=3,
        decimal_places=1,
        default=Decimal("38.0"),
        validators=PLAUSIBLE_CELSIUS,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(pk=1), name="single_household_settings"),
        ]

    def __str__(self):
        return "Household settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def clean(self):
        # A field that failed its own validation is None here.
        if (
            self.subfebrile_from is not None
            and self.febrile_from is not None
            and self.subfebrile_from >= self.febrile_from
        ):
            raise ValidationError("The subfebrile limit must be lower than the febrile limit.")

    @classmethod
    def load(cls) -> "HouseholdSettings":
        """The saved settings, or the defaults if nobody has changed them yet."""
        return cls.objects.filter(pk=1).first() or cls(pk=1)
