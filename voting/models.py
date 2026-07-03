from django.db import models
from django.utils import timezone
from account.models import CustomUser
# Create your models here.


class Election(models.Model):
    PHASE_CHOICES = (
        ("draft", "Draft"),
        ("setup", "Setup"),
        ("voting", "Voting"),
        ("closed", "Closed"),
        ("archived", "Archived"),
    )

    title = models.CharField(max_length=150, default="VOTURO Election")
    description = models.TextField(blank=True)
    phase = models.CharField(max_length=20, choices=PHASE_CHOICES, default="setup")
    is_current = models.BooleanField(default=True)
    results_published = models.BooleanField(default=False)
    results_published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_current", "-created_at"]

    def __str__(self):
        return self.title

    @classmethod
    def current(cls):
        election = cls.objects.filter(is_current=True).first()
        if election:
            return election
        election = cls.objects.first()
        if election:
            election.is_current = True
            election.save(update_fields=["is_current"])
            return election
        return cls.objects.create(title="VOTURO Election", is_current=True)

    def publish_results(self):
        self.results_published = True
        self.results_published_at = timezone.now()
        self.phase = "closed"
        self.save(update_fields=["results_published", "results_published_at", "phase", "updated_at"])

    def unpublish_results(self):
        self.results_published = False
        self.results_published_at = None
        self.save(update_fields=["results_published", "results_published_at", "updated_at"])


class Voter(models.Model):
    election = models.ForeignKey(Election, null=True, blank=True, on_delete=models.CASCADE)
    admin = models.OneToOneField(CustomUser, on_delete=models.CASCADE)
    phone = models.CharField(max_length=11, unique=True)  # Used for OTP
    otp = models.CharField(max_length=10, null=True)
    verified = models.BooleanField(default=False)
    voted = models.BooleanField(default=False)
    otp_sent = models.IntegerField(default=0)  # Control how many OTPs are sent

    def __str__(self):
        return self.admin.last_name + ", " + self.admin.first_name

    def save(self, *args, **kwargs):
        if self.election_id is None:
            self.election = Election.current()
        super().save(*args, **kwargs)


class Position(models.Model):
    election = models.ForeignKey(Election, null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    max_vote = models.IntegerField()
    priority = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["election", "name"], name="unique_position_per_election"),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self.election_id is None:
            self.election = Election.current()
        super().save(*args, **kwargs)


class Candidate(models.Model):
    fullname = models.CharField(max_length=50)
    photo = models.ImageField(upload_to="candidates")
    bio = models.TextField()
    position = models.ForeignKey(Position, on_delete=models.CASCADE)

    def __str__(self):
        return self.fullname


class Votes(models.Model):
    election = models.ForeignKey(Election, null=True, blank=True, on_delete=models.CASCADE)
    voter = models.ForeignKey(Voter, on_delete=models.CASCADE)
    position = models.ForeignKey(Position, on_delete=models.CASCADE)
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE)

    def save(self, *args, **kwargs):
        if self.election_id is None:
            self.election = self.position.election or Election.current()
        super().save(*args, **kwargs)


class ElectionSchedule(models.Model):
    election = models.OneToOneField(Election, null=True, blank=True, on_delete=models.CASCADE)
    start_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Election Schedule"
        verbose_name_plural = "Election Schedule"

    def __str__(self):
        if not self.is_active:
            return "Election schedule is not active"
        return f"{self.start_at} - {self.end_at}"

    def save(self, *args, **kwargs):
        if self.election_id is None:
            self.election = Election.current()
        super().save(*args, **kwargs)

    @classmethod
    def current(cls):
        schedule, _ = cls.objects.get_or_create(election=Election.current())
        return schedule

    @property
    def is_configured(self):
        return bool(self.is_active and self.start_at and self.end_at)

    @property
    def is_open(self):
        if not self.is_configured:
            return True
        now = timezone.now()
        return self.start_at <= now <= self.end_at

    @property
    def status_label(self):
        if not self.is_configured:
            return "Open"
        now = timezone.now()
        if now < self.start_at:
            return "Scheduled"
        if now > self.end_at:
            return "Closed"
        return "Open"


class AuditLog(models.Model):
    ACTION_CHOICES = (
        ("create", "Create"),
        ("update", "Update"),
        ("delete", "Delete"),
        ("vote", "Vote"),
        ("reset", "Reset"),
        ("export", "Export"),
        ("schedule", "Schedule"),
    )

    actor = models.ForeignKey(CustomUser, null=True, blank=True, on_delete=models.SET_NULL)
    election = models.ForeignKey(Election, null=True, blank=True, on_delete=models.CASCADE)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    target = models.CharField(max_length=100)
    description = models.TextField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        actor = self.actor or "System"
        return f"{actor} {self.action} {self.target}"

    def save(self, *args, **kwargs):
        if self.election_id is None:
            self.election = Election.current()
        super().save(*args, **kwargs)
