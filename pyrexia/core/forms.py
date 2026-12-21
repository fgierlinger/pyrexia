from django import forms

from pyrexia.core.models import HouseholdSettings


class HouseholdSettingsForm(forms.ModelForm):
    class Meta:
        model = HouseholdSettings
        fields = ["subfebrile_from", "febrile_from"]
        widgets = {
            name: forms.NumberInput(attrs={"inputmode": "decimal", "step": "0.1"})
            for name in fields
        }
