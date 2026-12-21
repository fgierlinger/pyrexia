import datetime as dt

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from pyrexia.core.models import (
    ApiToken,
    Diagnosis,
    Dose,
    HouseholdSettings,
    Medicine,
    Note,
    Person,
    Reading,
    User,
)

# A phone's clock may run slightly ahead of the server's.
CLOCK_DIFFERENCE = dt.timedelta(minutes=5)


class DecimalField(forms.DecimalField):
    """Accepts a decimal comma as well as a point.

    A text input, because iPhones can refuse the comma of their own keypad in a number input.
    """

    widget = forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"})

    def to_python(self, value):
        if isinstance(value, str):
            value = value.replace(",", ".")
        return super().to_python(value)


class HouseholdSettingsForm(forms.ModelForm):
    class Meta:
        model = HouseholdSettings
        fields = ["subfebrile_from", "febrile_from"]
        field_classes = {name: DecimalField for name in fields}
        widgets = {name: DecimalField.widget for name in fields}


class LocalDateTimeField(forms.DateTimeField):
    """A date and time picker in the household's time zone.

    Django refuses the hour that happens twice when daylight saving time ends. Nobody
    should be unable to log a dose that night, so this takes the later of the two that
    is not in the future.
    """

    widget = forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"})

    def to_python(self, value):
        if value in self.empty_values:
            return None
        try:
            local = parse_datetime(str(value))
        except ValueError:
            local = None
        if local is None:
            raise ValidationError(self.error_messages["invalid"], code="invalid")
        if timezone.is_aware(local):  # from the API
            return local
        latest = timezone.now() + CLOCK_DIFFERENCE
        times = [
            local.replace(fold=fold, tzinfo=timezone.get_current_timezone()).astimezone(dt.UTC)
            for fold in (1, 0)
        ]
        return next((time for time in times if time <= latest), times[-1])


class EntryForm(forms.ModelForm):
    """Base of all entry forms. A new entry's person is given; editing can correct it."""

    def __init__(self, *args, user: User, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["person"].queryset = offered(Person, self.instance.person_id)
        else:
            del self.fields["person"]

    def clean_at(self):
        at = self.cleaned_data["at"]
        if at > timezone.now() + CLOCK_DIFFERENCE:
            raise ValidationError("This time is in the future.")
        return at


class ReadingForm(EntryForm):
    class Meta:
        model = Reading
        fields = ["person", "celsius", "at"]
        field_classes = {"celsius": DecimalField, "at": LocalDateTimeField}
        widgets = {
            "celsius": forms.TextInput(attrs=DecimalField.widget.attrs | {"autofocus": True}),
            "at": LocalDateTimeField.widget,
        }


class DoseForm(EntryForm):
    class Meta:
        model = Dose
        fields = ["person", "medicine", "amount", "at", "given_by", "comment"]
        field_classes = {"amount": DecimalField, "at": LocalDateTimeField}
        widgets = {"amount": DecimalField.widget, "at": LocalDateTimeField.widget}

    def __init__(self, *args, user: User, **kwargs):
        super().__init__(*args, user=user, **kwargs)
        dose = self.instance
        self.fields["medicine"].queryset = offered(Medicine, dose.medicine_id)
        self.fields["medicine"].label_from_instance = lambda medicine: medicine.label
        self.fields["given_by"].queryset = User.objects.filter(
            Q(is_active=True) | Q(pk=dose.given_by_id)
        ).order_by("username")
        self.units = {m.pk: m.unit for m in self.fields["medicine"].queryset}
        self.last_amounts = {}
        if not dose.pk:
            self.initial["given_by"] = user.pk
            self._start_with_last_dose()

    def _start_with_last_dose(self):
        """Suggest the person's last medicine, and for each medicine their last amount."""
        doses = self.instance.person.doses.filter(medicine__hidden=False)
        for medicine, amount in doses.values_list("medicine_id", "amount"):
            if medicine not in self.last_amounts:
                self.last_amounts[medicine] = "" if amount is None else f"{amount.normalize():f}"
        medicine = self.initial.get("medicine") or next(iter(self.last_amounts), None)
        if medicine:
            self.initial["medicine"] = medicine
            self.initial["amount"] = self.last_amounts.get(medicine)


class NoteForm(EntryForm):
    class Meta:
        model = Note
        fields = ["person", "text", "at"]
        field_classes = {"at": LocalDateTimeField}
        widgets = {
            "text": forms.Textarea(attrs={"rows": 3, "autofocus": True}),
            "at": LocalDateTimeField.widget,
        }


class DiagnosisForm(EntryForm):
    class Meta:
        model = Diagnosis
        fields = ["person", "name", "on"]
        widgets = {
            "name": forms.TextInput(attrs={"autofocus": True}),
            "on": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        }

    def clean_on(self):
        on = self.cleaned_data["on"]
        if on > timezone.localdate():
            raise ValidationError("This date is in the future.")
        return on


def offered(model, current: int | None):
    """What can be chosen: everything not hidden, plus the entry's current one."""
    return model.objects.filter(Q(hidden=False) | Q(pk=current))


class ApiTokenForm(forms.ModelForm):
    class Meta:
        model = ApiToken
        fields = ["name", "can_write"]


class ItemForm(forms.ModelForm):
    """Base of the forms for persons and medicines. Only existing ones can be hidden."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            del self.fields["hidden"]


class PersonForm(ItemForm):
    class Meta:
        model = Person
        fields = ["name", "hidden"]


class MedicineForm(ItemForm):
    class Meta:
        model = Medicine
        fields = ["name", "unit", "active_ingredient", "hidden"]
        widgets = {"active_ingredient": forms.TextInput(attrs={"list": "ingredients"})}

    def ingredients(self) -> list[str]:
        """The active ingredients entered so far, to choose from."""
        names = Medicine.objects.exclude(active_ingredient="").values_list(
            "active_ingredient", flat=True
        )
        return sorted(set(names), key=str.casefold)

    def clean_active_ingredient(self):
        """Keep one spelling: "ibuprofen" becomes "Ibuprofen" if that exists already."""
        name = self.cleaned_data["active_ingredient"]
        known = {known.casefold(): known for known in self.ingredients()}
        if self.instance.pk and self["active_ingredient"].initial.casefold() == name.casefold():
            return name  # correcting this medicine's own spelling
        return known.get(name.casefold(), name)
