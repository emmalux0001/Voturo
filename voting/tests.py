from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from account.models import CustomUser
from voting.models import AuditLog, Candidate, ElectionSchedule, Position, Voter, Votes


@override_settings(SEND_OTP=False)
class VotingWorkflowTests(TestCase):
    def setUp(self):
        self.voter_user = CustomUser.objects.create_user(
            email="voter@example.com",
            password="pass12345",
            user_type="2",
            first_name="Ada",
            last_name="Voter",
        )
        self.voter = Voter.objects.create(admin=self.voter_user, phone="08000000001", verified=True)
        self.position = Position.objects.create(name="President", max_vote=1, priority=1)
        self.candidate = Candidate.objects.create(
            fullname="Candidate One",
            bio="Manifesto",
            position=self.position,
            photo="candidates/test.jpg",
        )
        self.client.force_login(self.voter_user)

    def test_scheduled_election_blocks_ballot_access_before_start(self):
        schedule = ElectionSchedule.current()
        schedule.is_active = True
        schedule.start_at = timezone.now() + timedelta(days=1)
        schedule.end_at = timezone.now() + timedelta(days=2)
        schedule.save()

        response = self.client.get(reverse("show_ballot"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "voting/voter/scheduled.html")

    def test_voter_can_submit_once_only(self):
        response = self.client.post(
            reverse("submit_ballot"),
            {
                slugify(self.position.name): str(self.candidate.id),
                "submit_vote": "1",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Votes.objects.filter(voter=self.voter).count(), 1)
        self.voter.refresh_from_db()
        self.assertTrue(self.voter.voted)
        self.assertTrue(AuditLog.objects.filter(action="vote", target="Ballot").exists())

        self.client.post(
            reverse("submit_ballot"),
            {
                slugify(self.position.name): str(self.candidate.id),
                "submit_vote": "1",
            },
        )

        self.assertEqual(Votes.objects.filter(voter=self.voter).count(), 1)

    def test_max_vote_limit_blocks_too_many_candidates(self):
        Votes.objects.all().delete()
        self.voter.voted = False
        self.voter.save()
        position = Position.objects.create(name="Board Members", max_vote=2, priority=2)
        candidates = [
            Candidate.objects.create(
                fullname=f"Board Candidate {index}",
                bio="Bio",
                position=position,
                photo=f"candidates/board-{index}.jpg",
            )
            for index in range(3)
        ]

        response = self.client.post(
            reverse("submit_ballot"),
            {
                f"{slugify(position.name)}[]": [str(candidate.id) for candidate in candidates],
                "submit_vote": "1",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Votes.objects.filter(position=position).count(), 0)


class AdminProfessionalControlsTests(TestCase):
    def setUp(self):
        self.admin_user = CustomUser.objects.create_user(
            email="admin@example.com",
            password="pass12345",
            user_type="1",
            first_name="System",
            last_name="Admin",
        )
        self.client.force_login(self.admin_user)

    def test_admin_position_crud_creates_audit_logs(self):
        self.client.post(reverse("viewPositions"), {"name": "Treasurer", "max_vote": "1"})
        position = Position.objects.get(name="Treasurer")
        self.assertTrue(AuditLog.objects.filter(action="create", target="Position").exists())

        self.client.post(reverse("updatePosition"), {"id": position.id, "name": "Chief Treasurer", "max_vote": "1"})
        position.refresh_from_db()
        self.assertEqual(position.name, "Chief Treasurer")
        self.assertTrue(AuditLog.objects.filter(action="update", target="Position").exists())

        self.client.post(reverse("deletePosition"), {"id": position.id})
        self.assertFalse(Position.objects.filter(id=position.id).exists())
        self.assertTrue(AuditLog.objects.filter(action="delete", target="Position").exists())

    def test_admin_can_schedule_election_and_audit_change(self):
        start_at = (timezone.now() + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
        end_at = (timezone.now() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")

        response = self.client.post(
            reverse("election_schedule"),
            {
                "is_active": "on",
                "start_at": start_at,
                "end_at": end_at,
            },
        )

        self.assertEqual(response.status_code, 302)
        schedule = ElectionSchedule.current()
        self.assertTrue(schedule.is_active)
        self.assertTrue(AuditLog.objects.filter(action="schedule", target="Election Schedule").exists())

    def test_csv_export_contains_timestamp_and_vote_rows(self):
        voter_user = CustomUser.objects.create_user(
            email="csv-voter@example.com",
            password="pass12345",
            user_type="2",
            first_name="Csv",
            last_name="Voter",
        )
        voter = Voter.objects.create(admin=voter_user, phone="08000000002")
        position = Position.objects.create(name="Secretary", max_vote=1, priority=1)
        candidate = Candidate.objects.create(
            fullname="CSV Candidate",
            bio="Bio",
            position=position,
            photo="candidates/csv.jpg",
        )
        Votes.objects.create(voter=voter, position=position, candidate=candidate)

        response = self.client.get(reverse("exportVotesCsv"))

        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn("Generated At", content)
        self.assertIn("CSV Candidate", content)
        self.assertTrue(AuditLog.objects.filter(action="export", target="Votes").exists())
