from collections.abc import Iterable
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import caldav
import icalendar
from caldav.lib.error import NotFoundError
from freezegun import freeze_time

from odoo.tests import TransactionCase, tagged

from .common import CaldavTestCommon

WEEKDAY_MAP = {
    0: "SUN",
    1: "MON",
    2: "TUE",
    3: "WED",
    4: "THU",
    5: "FRI",
    6: "SAT",
}


def _get_ics_path(filename):
    return Path(__file__).parent / "samples" / filename


def _load_ical_events(ics_paths):
    """Load and parse ICS files into icalendar.Calendar objects."""
    if not ics_paths:
        return []
    if not isinstance(ics_paths, Iterable):
        ics_paths = [ics_paths]
    events = []
    for ics_path in ics_paths:
        with ics_path.open("rb") as file:
            events.append(icalendar.Calendar.from_ical(file.read()))
    return events


def _update_event_timestamps(ical_events, last_modified):
    """Update last-modified and dtstamp on all VEVENT subcomponents."""
    for event in ical_events:
        for subcomponent in event.subcomponents:
            if subcomponent.name == "VEVENT":
                subcomponent["last-modified"] = icalendar.vDatetime(last_modified)
                subcomponent["dtstamp"] = icalendar.vDatetime(last_modified)


def _futurize_events(ical_events):
    """Shift event start/end times to now, preserving duration."""
    for event in ical_events:
        for subcomponent in event.subcomponents:
            if subcomponent.name == "VEVENT":
                start = subcomponent.get("dtstart") and subcomponent.decoded("dtstart")
                end = subcomponent.get("dtend") and subcomponent.decoded("dtend")
                duration = end - start
                subcomponent["dtstart"] = icalendar.vDDDTypes(datetime.now())
                subcomponent["dtend"] = icalendar.vDDDTypes(datetime.now() + duration)


def _build_caldav_events(ical_calendars):
    """Convert icalendar.Calendar objects to caldav.Event objects.

    Args:
        ical_calendars: List of icalendar.Calendar objects loaded from ICS files.

    Returns:
        List of caldav.Event objects. Each calendar is converted to a caldav.Event,
        preserving all VEVENT components (including those with recurrence-id).
    """
    # Each calendar from an ICS file becomes one caldav.Event
    # The calendar already contains all VEVENTs (base + exceptions)
    return [caldav.Event(data=cal.to_ical()) for cal in ical_calendars]


@contextmanager
def _patch_caldav_with_events_from_ics(
    ics_paths, user, last_modified=None, futurize=True
):
    """Context manager to patch caldav.DAVClient with events from ICS files."""
    with patch("caldav.DAVClient") as MockDAVClient:
        mock_client = MockDAVClient.return_value
        mock_calendars = {}

        def calendar_side_effect(url):
            if url not in mock_calendars:
                mock_cal = MagicMock()
                mock_cal.events = MagicMock(return_value=[])
                mock_cal.event_by_uid = MagicMock()
                mock_calendars[url] = mock_cal
            return mock_calendars[url]

        mock_client.calendar = calendar_side_effect
        mock_calendar = calendar_side_effect(user.caldav_calendar_url)

        ical_events = _load_ical_events(ics_paths)
        if last_modified:
            _update_event_timestamps(ical_events, last_modified)
        if futurize:
            _futurize_events(ical_events)

        caldav_events = _build_caldav_events(ical_events)
        mock_calendar.events.return_value = caldav_events
        user._compute_is_caldav_enabled()
        yield


@tagged("post_install", "-at_install")
class TestCalendarEvent(TransactionCase, CaldavTestCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.users"].search([])._compute_is_caldav_enabled()
        cls.user_1_url = "https://mycaldav.test.com/test1calendar"
        cls.user_1 = cls._generate_user(
            "test1",
            caldav_username="user1",
            caldav_password="pass1",
            caldav_url=cls.user_1_url,
        )
        cls.user_2_url = "https://mycaldav.test.com/test2calendar"
        cls.user_2 = cls._generate_user(
            "test2",
            caldav_username="user2",
            caldav_password="pass2",
            caldav_url=cls.user_2_url,
        )
        cls.user_3_url = "https://mycaldav.test.com/test3calendar"
        cls.user_3 = cls._generate_user(
            "test3",
            caldav_username="user3",
            caldav_password="pass3",
            caldav_url=cls.user_3_url,
        )

    def test_basic_past_event_from_server_no_create(self):
        user = self.user_1
        ics_path = _get_ics_path("basic.ics")
        with _patch_caldav_with_events_from_ics(ics_path, user, futurize=False):
            current_events = self.env["calendar.event"].search([])
            self.env["calendar.event"].poll_caldav_server()
            events_after_sync = self.env["calendar.event"].search([])
            new_events = events_after_sync - current_events
            self.assertEqual(len(new_events), 0)

    def test_open_ended_series_started_in_the_past_is_imported(self):
        """A weekly block set up months ago is still happening today.

        Its DTEND describes only the first occurrence, so it must not be read
        as "this event is in the past" -- that is what kept recurring time
        blocks out of Odoo entirely.
        """
        user = self.user_1
        ics_path = _get_ics_path("test_recurring_open_ended.ics")
        before = self.env["calendar.event"].search([])
        with _patch_caldav_with_events_from_ics(ics_path, user, futurize=False):
            self.env["calendar.event"].poll_caldav_server()
        created = self.env["calendar.event"].search([]) - before
        self.assertTrue(created, "an open-ended series must be imported")
        self.assertEqual(created[0].name, "Daily Planning")
        self.assertTrue(created[0].recurrency)

    def test_bounded_series_entirely_in_the_past_is_skipped(self):
        """The past-event guard still holds for a series that has finished:
        test_recurring.ics runs 10 weeks from 2024-10-08 and is long over."""
        user = self.user_1
        ics_path = _get_ics_path("test_recurring.ics")
        before = self.env["calendar.event"].search([])
        with _patch_caldav_with_events_from_ics(ics_path, user, futurize=False):
            self.env["calendar.event"].poll_caldav_server()
        self.assertFalse(
            self.env["calendar.event"].search([]) - before,
            "a series whose last occurrence has passed must still be skipped",
        )

    def test_orphaned_recurrence_with_differing_occurrence_does_not_crash(self):
        """Poll must survive a recurring series that vanished from the server.

        Clearing the series unlinks every occurrence, including the ones that
        differ from the base event -- which are in the orphan set too. Without
        an exists() check the poll unlinks them twice, raises, and rolls back
        the whole sync, so nothing is ever imported again.
        """
        user = self.user_1
        with _patch_caldav_with_events_from_ics([], user):
            base = (
                self.env["calendar.event"]
                .with_user(user)
                .with_context(caldav_no_sync=True)
                .create(
                    {
                        "name": "Vanished series",
                        "start": datetime(2026, 9, 15, 13, 0, 0),
                        "stop": datetime(2026, 9, 15, 14, 0, 0),
                        "partner_ids": [(6, 0, [user.partner_id.id])],
                        "recurrency": True,
                        "rrule_type": "weekly",
                        "end_type": "count",
                        "count": 3,
                        "tue": True,
                    }
                )
            )
            self.env.invalidate_all()
            occurrences = base.recurrence_id.calendar_event_ids
            self.assertEqual(len(occurrences), 3)
            # It was on the server (only then is "missing there" a deletion).
            occurrences._mark_caldav_on_server()
            (occurrences - base)[0].with_context(caldav_no_sync=True).write(
                {"location": "somewhere else"}
            )
            self.assertTrue((occurrences - base)[0].differs_from_base_event)

            calendar = caldav.DAVClient.return_value.calendar(user.caldav_calendar_url)
            calendar.event_by_uid = MagicMock(side_effect=NotFoundError("gone"))

            # The bug surfaced as "Record does not exist or has been deleted".
            self.env["calendar.event"].poll_caldav_server()

        self.assertFalse(
            occurrences.exists().filtered("active"),
            "the vanished series should be cleared from the Odoo calendar",
        )
        self.assertEqual(
            len(occurrences.exists()), 3, "archived, not deleted: recoverable"
        )

    def test_recurring_from_server_create(self):
        user = self.user_1
        ics_path = _get_ics_path("test_recurring.ics")
        with _patch_caldav_with_events_from_ics(ics_path, user):
            self.env["calendar.event"].poll_caldav_server()
        events = self.env["calendar.event"].search(
            [("partner_id", "=", user.partner_id.id)]
        )
        self.assertEqual(len(events), 10)

    @freeze_time("2024-10-07")
    def test_recurring_allday_from_server_create(self):
        """Test that all-day recurring events (with DATE instead of DATETIME) are
        handled.

        This tests the fix for the bug where dtstart.astimezone(utc) was called
        without checking if dtstart is a datetime (has astimezone) or a date (doesn't).
        """
        user = self.user_1
        ics_path = _get_ics_path("test_recurring_allday.ics")
        with _patch_caldav_with_events_from_ics(ics_path, user, futurize=False):
            self.env["calendar.event"].poll_caldav_server()
        events = self.env["calendar.event"].search(
            [("partner_id", "=", user.partner_id.id)]
        )
        self.assertEqual(len(events), 5)

    def test_multiple_attendees_event_from_server_create(self):
        user = self.user_1
        ics_path = _get_ics_path("test_multi_attendee.ics")
        with _patch_caldav_with_events_from_ics(ics_path, user):
            self.env["calendar.event"].poll_caldav_server()
        event = self.env["calendar.event"].search([("user_id", "=", user.id)])
        self.assertEqual(len(event.attendee_ids), 3)
        self.assertIn(user.partner_id, event.attendee_ids.partner_id)

    def test_multiple_attendees_event_from_server_update(self):
        user = self.user_1
        ics_path = _get_ics_path("test_multi_attendee.ics")
        with _patch_caldav_with_events_from_ics(ics_path, user):
            self.env["calendar.event"].poll_caldav_server()
        event = self.env["calendar.event"].search([("user_id", "=", user.id)])
        ics_path = _get_ics_path("test_multi_attendee_update.ics")
        # Use a future timestamp to ensure the update is not considered outdated
        future_time = datetime.now(timezone.utc) + timedelta(seconds=5)
        with _patch_caldav_with_events_from_ics(
            ics_path, user, last_modified=future_time
        ):
            self.env["calendar.event"].poll_caldav_server()
        # Refresh the event record after the update
        event.invalidate_recordset()
        self.assertEqual(len(event.attendee_ids), 2)
        self.assertIn(user.partner_id, event.attendee_ids.partner_id)

    def test_multiple_attendees_event_from_server_delete(self):
        user = self.user_1
        ics_path = _get_ics_path("test_multi_attendee.ics")
        with _patch_caldav_with_events_from_ics(ics_path, user):
            self.env["calendar.event"].poll_caldav_server()
        # Passing None as ics_path means no events returned from server
        with _patch_caldav_with_events_from_ics(None, user):
            self.env["calendar.event"].poll_caldav_server()
        event = self.env["calendar.event"].search([("user_id", "=", user.id)])
        self.assertFalse(event)

    def test_multiple_user_attendees_event_from_server_create(self):
        """Test event has:
        Organizer: user1 (test1@example.com)
        Attendees: user2 and user3 (test2@example.com, test3@example.com)
        """
        user1 = self.user_1
        user2 = self.user_2
        user3 = self.user_3
        ics_path = _get_ics_path("test_multi_user.ics")
        with _patch_caldav_with_events_from_ics(ics_path, user1):
            self.env["calendar.event"].poll_caldav_server()
        with _patch_caldav_with_events_from_ics(ics_path, user2):
            self.env["calendar.event"].poll_caldav_server()
        with _patch_caldav_with_events_from_ics(ics_path, user3):
            self.env["calendar.event"].poll_caldav_server()
        event = self.env["calendar.event"].search(
            [("caldav_uid", "=", "2495546B-5C9A-4632-AAD3-A179EF83CF20")]
        )
        self.assertEqual(len(event), 1)
        # Make sure the event wasn't duplicated all over the place
        other_user_events = self.env["calendar.event"].search(
            [("user_id", "in", [user2.id, user3.id])]
        )
        self.assertFalse(other_user_events)
        self.assertIn(user2.partner_id, event.partner_ids)
        self.assertIn(user3.partner_id, event.partner_ids)

    def test_multiple_user_attendees_event_from_server_update(self):
        """Test event has (as in above test):
        Organizer: user1 (test1@example.com)
        Attendees: user2 and user3 (test2@example.com, test3@example.com)
        """
        user1 = self.user_1
        user2 = self.user_2
        user3 = self.user_3
        ics_path = _get_ics_path("test_multi_user.ics")
        with _patch_caldav_with_events_from_ics(ics_path, user1):
            self.env["calendar.event"].poll_caldav_server()
        with _patch_caldav_with_events_from_ics(ics_path, user2):
            self.env["calendar.event"].poll_caldav_server()
        with _patch_caldav_with_events_from_ics(ics_path, user3):
            self.env["calendar.event"].poll_caldav_server()
        notification_method = (
            "odoo.addons.calendar.models.calendar_attendee"
            ".CalendarAttendee._notify_attendees"
        )
        # Now update it to remove one attendee
        # Shuffle the user polling order just to test more robustly
        ics_path = _get_ics_path("test_multi_user_update.ics")
        with (
            _patch_caldav_with_events_from_ics(
                ics_path, user2, last_modified=datetime.now(timezone.utc)
            ),
            patch(notification_method) as mock_notification_method,
        ):
            self.env["calendar.event"].poll_caldav_server()
            mock_notification_method.assert_not_called()
        with (
            _patch_caldav_with_events_from_ics(
                ics_path, user3, last_modified=datetime.now(timezone.utc)
            ),
            patch(notification_method) as mock_notification_method,
        ):
            self.env["calendar.event"].poll_caldav_server()
            mock_notification_method.assert_not_called()
        with (
            _patch_caldav_with_events_from_ics(
                ics_path, user1, last_modified=datetime.now(timezone.utc)
            ),
            patch(notification_method) as mock_notification_method,
        ):
            self.env["calendar.event"].poll_caldav_server()
            mock_notification_method.assert_not_called()
        event = self.env["calendar.event"].search(
            [("caldav_uid", "=", "2495546B-5C9A-4632-AAD3-A179EF83CF20")]
        )
        self.assertIn(user3.partner_id, event.partner_ids)
        self.assertNotIn(user2.partner_id, event.partner_ids)
        self.assertEqual(len(event.attendee_ids), 2)

    def test_moved_on_server_keeps_own_partner_with_shared_email(self):
        """An event created in Odoo then moved on the server keeps its
        organizer as attendee, even when another user has the same email.

        The poll matched attendees by email only: the organizer's partner was
        swapped for the other user's one and the event left their calendar."""
        user = self.user_1
        other = self._generate_user("aaa_same_email")
        other.partner_id.email = user.partner_id.email
        start = datetime.now().replace(microsecond=0) + timedelta(days=2)
        event = (
            self.env["calendar.event"]
            .with_user(user)
            .with_context(caldav_no_sync=True)
            .create(
                {
                    "name": "Created in Odoo",
                    "start": start,
                    "stop": start + timedelta(hours=1),
                    "user_id": user.id,
                    "partner_ids": [(6, 0, user.partner_id.ids)],
                }
            )
        )
        event.sudo().write({"caldav_on_server": True})

        moved = start + timedelta(hours=3)
        vevent = icalendar.Event()
        vevent.add("uid", event.caldav_uid)
        vevent.add("summary", "Created in Odoo")
        vevent.add("dtstart", moved.replace(tzinfo=timezone.utc))
        vevent.add("dtend", (moved + timedelta(hours=1)).replace(tzinfo=timezone.utc))
        vevent.add("last-modified", datetime.now(timezone.utc) + timedelta(minutes=1))
        organizer = icalendar.vCalAddress(f"MAILTO:{user.partner_id.email}")
        organizer.params["SCHEDULE-AGENT"] = icalendar.vText("CLIENT")
        vevent["organizer"] = organizer
        vcalendar = icalendar.Calendar()
        vcalendar.add_component(vevent)

        with patch("caldav.DAVClient") as MockDAVClient:
            calendar = MockDAVClient.return_value.calendar.return_value
            calendar.events.return_value = [caldav.Event(data=vcalendar.to_ical())]
            self.env["calendar.event"].poll_caldav_server()

        event.invalidate_recordset()
        self.assertTrue(event.active)
        self.assertEqual(event.start, moved)
        self.assertIn(user.partner_id, event.partner_ids)
        self.assertNotIn(other.partner_id, event.partner_ids)
