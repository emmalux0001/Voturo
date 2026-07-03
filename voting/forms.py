from django import forms
from .models import *
from account.forms import FormSettings


class VoterForm(FormSettings):
    class Meta:
        model = Voter
        fields = ['phone']


class ElectionForm(FormSettings):
    class Meta:
        model = Election
        fields = ["title", "description", "phase"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class PositionForm(FormSettings):
    class Meta:
        model = Position
        fields = ['name', 'max_vote']


class CandidateForm(FormSettings):
    class Meta:
        model = Candidate
        fields = ['fullname', 'bio', 'position', 'photo']


class ElectionScheduleForm(forms.ModelForm):
    start_at = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}),
        input_formats=["%Y-%m-%dT%H:%M"],
    )
    end_at = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}),
        input_formats=["%Y-%m-%dT%H:%M"],
    )

    class Meta:
        model = ElectionSchedule
        fields = ["is_active", "start_at", "end_at"]
        widgets = {
            "is_active": forms.CheckboxInput(attrs={"class": "schedule-toggle"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ["start_at", "end_at"]:
            value = getattr(self.instance, field_name, None)
            if value:
                self.fields[field_name].initial = value.strftime("%Y-%m-%dT%H:%M")

    def clean(self):
        cleaned_data = super().clean()
        is_active = cleaned_data.get("is_active")
        start_at = cleaned_data.get("start_at")
        end_at = cleaned_data.get("end_at")

        if is_active and (not start_at or not end_at):
            raise forms.ValidationError("Start and end date/time are required when scheduling is active.")

        if start_at and end_at and end_at <= start_at:
            raise forms.ValidationError("End date/time must be later than the start date/time.")

        return cleaned_data
