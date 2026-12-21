import hashlib
import secrets
from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

PLAUSIBLE_CELSIUS = [MinValueValidator(Decimal("35")), MaxValueValidator(Decimal("42"))]
MEASURABLE_CELSIUS = [MinValueValidator(Decimal("30")), MaxValueValidator(Decimal("45"))]


class User(AbstractUser):
    """Someone who can log in. Not linked to the persons whose health is logged."""


class ApiToken(models.Model):
    """Lets a program act for a user. Only a hash is stored, so it can be shown just once."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="api_tokens")
    name = models.CharField(max_length=100, help_text="Where you use it, such as iPhone shortcut.")
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    can_write = models.BooleanField(
        "Can log entries", default=False, help_text="Without this, it can only read."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = [Lower("name"), "pk"]

    def __str__(self):
        return self.name

    def issue(self) -> str:
        """Save this with a new token, and return the token."""
        token = f"pyrexia_{secrets.token_urlsafe(32)}"
        self.token_hash = self.hash(token)
        self.save()
        return token

    @staticmethod
    def hash(token: str) -> str:
        # The token is long and random, so it needs no slow password hash.
        return hashlib.sha256(token.encode()).hexdigest()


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

    def level(self, celsius: Decimal) -> str:
        if celsius >= self.febrile_from:
            return "febrile"
        if celsius >= self.subfebrile_from:
            return "subfebrile"
        return "normal"

    @classmethod
    def load(cls) -> "HouseholdSettings":
        """The saved settings, or the defaults if nobody has changed them yet."""
        return cls.objects.filter(pk=1).first() or cls(pk=1)


def unique_name(model: str) -> models.UniqueConstraint:
    return models.UniqueConstraint(
        Lower("name"),
        name=f"unique_{model}_name",
        violation_error_message=f"There is already a {model} with this name.",
    )


class Person(models.Model):
    name = models.CharField(max_length=100)
    hidden = models.BooleanField(
        default=False, help_text="No longer offered for logging. Entries are kept."
    )

    class Meta:
        ordering = [Lower("name")]
        constraints = [unique_name("person")]

    def __str__(self):
        return self.name


class Medicine(models.Model):
    name = models.CharField(
        max_length=100, help_text="As on the package, for example Nurofen syrup."
    )
    unit = models.CharField(
        max_length=20, blank=True, help_text="For example ml or tablet. Leave empty for creams."
    )
    active_ingredient = models.CharField(
        max_length=100,
        blank=True,
        help_text="For example ibuprofen. Medicines with the same one are shown together.",
    )
    hidden = models.BooleanField(
        default=False, help_text="No longer offered for logging. Entries are kept."
    )

    class Meta:
        ordering = [Lower("name")]
        constraints = [unique_name("medicine")]

    def __str__(self):
        return self.name

    @property
    def label(self) -> str:
        """The name with the active ingredient, unless that would only repeat it."""
        if self.active_ingredient.casefold() in ("", self.name.casefold()):
            return self.name
        return f"{self.name} ({self.active_ingredient})"

    @property
    def substance(self) -> str:
        """What the overview groups doses by: the active ingredient, or else the name."""
        return self.active_ingredient or self.name


class Reading(models.Model):
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="readings")
    at = models.DateTimeField("Time", default=timezone.now)
    celsius = models.DecimalField(
        "Temperature (°C)", max_digits=3, decimal_places=1, validators=MEASURABLE_CELSIUS
    )

    class Meta:
        ordering = ["-at", "-pk"]
        indexes = [models.Index(fields=["person", "-at"])]

    def __str__(self):
        return f"{self.celsius} °C"


class Dose(models.Model):
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="doses")
    medicine = models.ForeignKey(Medicine, on_delete=models.PROTECT, related_name="doses")
    amount = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    at = models.DateTimeField("Time", default=timezone.now)
    given_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="doses_given")
    comment = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-at", "-pk"]
        indexes = [models.Index(fields=["person", "-at"])]

    def __str__(self):
        return f"{self.medicine} {self.quantity}".strip()

    @property
    def quantity(self) -> str:
        """The amount with its unit, such as "2.5 ml"; empty if no amount was logged."""
        if self.amount is None:
            return ""
        return f"{self.amount.normalize():f} {self.medicine.unit}".strip()


class Note(models.Model):
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="notes")
    text = models.TextField("Note", max_length=1000)
    at = models.DateTimeField("Time", default=timezone.now)

    class Meta:
        ordering = ["-at", "-pk"]
        indexes = [models.Index(fields=["person", "-at"])]

    def __str__(self):
        return self.text


class Diagnosis(models.Model):
    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="diagnoses")
    name = models.CharField("Diagnosis", max_length=200)
    on = models.DateField("Date", default=timezone.localdate)

    class Meta:
        ordering = ["-on", "-pk"]
        indexes = [models.Index(fields=["person", "-on"])]

    def __str__(self):
        return self.name
